from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.models.enums import FsrsCardState, RecallRating
from app.models.learning import Flashcard
from app.models.reviews import FsrsState
from app.modules.fsrs.quiz_service import apply_review, pick_next_card, review_intervals

NOW = datetime(2026, 12, 2, 14, tzinfo=UTC)
SEED = UUID(int=1)


def scheduled_card(due_offset: timedelta):
    card = Flashcard(id=uuid4())
    return card, FsrsState(state=FsrsCardState.REVIEW, due_at=NOW + due_offset)


def new_state():
    return FsrsState(
        flashcard_id=uuid4(), state=FsrsCardState.NEW, repetitions=0, lapses=0,
    )


def test_picks_most_overdue_card_before_new_and_future_cards():
    due_now = scheduled_card(timedelta())
    overdue = scheduled_card(-timedelta(minutes=10))
    future = scheduled_card(timedelta(minutes=10))
    new = (Flashcard(id=uuid4()), None)

    assert pick_next_card([new, future, due_now, overdue], NOW, set(), SEED) == overdue
    assert pick_next_card([new, future, due_now], NOW, set(), SEED) == due_now


def test_picks_new_cards_in_a_repeatable_order_for_each_quiz():
    future = scheduled_card(timedelta(minutes=10))
    new_cards = [(Flashcard(id=UUID(int=i)), None) for i in range(1, 8)]
    new_cards.append((Flashcard(id=UUID(int=8)), new_state()))

    def order(cards, seed):
        done = set()
        result = []
        for _ in new_cards:
            card, _ = pick_next_card(cards, NOW, done, seed)
            result.append(card.id)
            done.add(card.id)
        assert pick_next_card(cards, NOW, done, seed) == future
        return result

    cards = [future, *new_cards]
    first_order = order(cards, SEED)
    assert set(first_order) == {card.id for card, _ in new_cards}
    assert order(cards[::-1], SEED) == first_order
    assert order(cards, UUID(int=2)) != first_order
    assert pick_next_card(cards, NOW + timedelta(minutes=10), set(), SEED) == future


def test_equal_due_times_have_a_stable_order():
    first = scheduled_card(timedelta(minutes=10))
    second = scheduled_card(timedelta(minutes=10))
    expected = min([first, second], key=lambda pair: pair[0].id)

    assert pick_next_card([first, second], NOW, set(), SEED) == expected
    assert pick_next_card([second, first], NOW, set(), SEED) == expected


def test_picks_the_soonest_remaining_card_and_stops_after_all_are_done():
    due = scheduled_card(-timedelta(minutes=2))
    soon = scheduled_card(timedelta(minutes=5))
    later = scheduled_card(timedelta(minutes=10))
    new = (Flashcard(id=uuid4()), None)
    cards = [due, later, soon, new]
    done = {due[0].id, new[0].id}

    assert pick_next_card(cards, NOW, done, SEED) == soon
    assert pick_next_card(cards, NOW, done | {soon[0].id}, SEED) == later
    assert pick_next_card(cards, NOW, {card.id for card, _ in cards}, SEED) is None
    assert pick_next_card([], NOW, set(), SEED) is None


@pytest.mark.parametrize(
    ("rating", "step", "interval"),
    [
        (RecallRating.AGAIN, 0, timedelta(minutes=1)),
        (RecallRating.HARD, 0, timedelta(minutes=5, seconds=30)),
        (RecallRating.GOOD, 1, timedelta(minutes=10)),
    ],
)
def test_first_learning_review_uses_fsrs_steps(rating, step, interval):
    state = new_state()

    apply_review(state, rating, NOW)

    assert state.state == FsrsCardState.LEARNING
    assert state.step == step
    assert state.last_review == NOW
    assert state.due_at == NOW + interval
    assert state.repetitions == 1
    assert state.lapses == 0
    assert state.stability > 0
    assert 1 <= state.difficulty <= 10


def test_easy_graduates_a_card_and_again_in_review_counts_one_lapse():
    state = new_state()

    apply_review(state, RecallRating.EASY, NOW)
    assert state.state == FsrsCardState.REVIEW
    assert state.step is None
    assert state.due_at == NOW + timedelta(days=8)

    reviewed_at = state.due_at
    apply_review(state, RecallRating.AGAIN, reviewed_at)
    assert state.state == FsrsCardState.RELEARNING
    assert state.step == 0
    assert state.due_at == reviewed_at + timedelta(minutes=10)
    assert state.lapses == 1

    apply_review(state, RecallRating.AGAIN, state.due_at)
    assert state.lapses == 1
    assert state.repetitions == 3


def test_preview_for_an_unstudied_card_uses_the_scheduler_defaults():
    assert review_intervals(uuid4(), None, NOW) == {
        RecallRating.AGAIN: 60,
        RecallRating.HARD: 330,
        RecallRating.GOOD: 600,
        RecallRating.EASY: 8 * 86400,
    }


@pytest.mark.parametrize("already_learned", [False, True])
@pytest.mark.parametrize("rating", list(RecallRating))
def test_preview_matches_the_saved_interval_without_mutating_state(already_learned, rating):
    state = new_state()
    if already_learned:
        apply_review(state, RecallRating.EASY, NOW - timedelta(days=8))
    before = vars(state).copy()

    preview = review_intervals(state.flashcard_id, state, NOW)
    assert vars(state) == before
    assert set(preview) == set(RecallRating)

    apply_review(state, rating, NOW)
    assert state.due_at - state.last_review == timedelta(seconds=preview[rating])
