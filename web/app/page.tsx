const API_HEALTH_URL = "http://127.0.0.1:8000/health";
const COVERAGE_MEMO_REPO = "https://github.com/aoathout/fde-coverage-memo";
const OPS_DASHBOARD_REPO = "https://github.com/aoathout/fde-ops-dashboard";

export default function Home() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <p className="text-sm font-medium text-neutral-500">
        Forward-deployed portfolio · Project 3
      </p>
      <h1 className="mt-2 text-3xl font-medium tracking-tight text-neutral-900">
        Cedar Ridge invoice intake
      </h1>
      <p className="mt-4 text-lg text-neutral-700">
        Status: planning and foundations. This page is the review-UI shell.
        Extraction, validation, and ledger posting are the next phase.
      </p>
      <ul className="mt-6 list-disc space-y-2 pl-5 text-neutral-800">
        <li>
          API health check, once the service is running:{" "}
          <a className="text-blue-700 underline" href={API_HEALTH_URL}>
            {API_HEALTH_URL}
          </a>
        </li>
        <li>
          Plan: <code>docs/PLAN.md</code>
        </li>
        <li>
          Sister repos:{" "}
          <a className="text-blue-700 underline" href={COVERAGE_MEMO_REPO}>
            coverage memo
          </a>
          {", "}
          <a className="text-blue-700 underline" href={OPS_DASHBOARD_REPO}>
            ops dashboard
          </a>
        </li>
      </ul>
    </main>
  );
}
