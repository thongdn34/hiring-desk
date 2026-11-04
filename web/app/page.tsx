import { ArrowRightIcon, MicrophoneIcon, UsersIcon } from "@phosphor-icons/react/ssr";
import Link from "next/link";

export default function HomePage() {
  return (
    <main id="content" className="page page-home">
      <div className="page-intro">
        <h1>Hiring desk</h1>
        <p>Six questions for the candidate. A board for the person who scores them.</p>
      </div>
      <ul className="desk-list">
        <li className="desk-card">
          <span className="icon-badge">
            <MicrophoneIcon size={24} weight="regular" aria-hidden="true" />
          </span>
          <h2>Candidate</h2>
          <p>Choose a role, answer one question at a time, and keep a draft in this browser.</p>
          <Link className="button button-accent" href="/interview">
            Interview
            <ArrowRightIcon size={20} weight="regular" aria-hidden="true" />
          </Link>
        </li>
        <li className="desk-card">
          <span className="icon-badge">
            <UsersIcon size={24} weight="regular" aria-hidden="true" />
          </span>
          <h2>Reviewer</h2>
          <p>Sign in, open a role, and record a score when an answer needs a person.</p>
          <Link className="button button-primary" href="/hr">
            HR desk
            <ArrowRightIcon size={20} weight="regular" aria-hidden="true" />
          </Link>
        </li>
      </ul>
    </main>
  );
}
