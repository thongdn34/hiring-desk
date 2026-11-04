"use client";

import { MicrophoneIcon, UsersIcon } from "@phosphor-icons/react/ssr";
import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/interview", label: "Interview", icon: MicrophoneIcon },
  { href: "/hr", label: "HR desk", icon: UsersIcon },
];

export function SiteHeader() {
  const pathname = usePathname();

  return (
    <header className="site-header">
      <Link className="wordmark" href="/">
        Hiring desk
      </Link>
      <nav className="site-nav" aria-label="Desks">
        <ul>
          {LINKS.map(({ href, label, icon: Icon }) => (
            <li key={href}>
              <Link href={href} aria-current={pathname === href ? "page" : undefined}>
                <Icon size={20} weight="regular" aria-hidden="true" />
                {label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  );
}
