import { type ReactNode } from "react";

export function StatsTable({
  id,
  title,
  rows,
}: {
  id: string;
  title: string;
  rows: [string, ReactNode][];
}) {
  return (
    <section className="document-section" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <table className="quiz-stats" aria-labelledby={id}>
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
