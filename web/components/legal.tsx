/** Shared layout for the Licences, Privacy and Terms pages: short titled sections in plain words. */
import type { ReactNode } from "react";
import { Icon, type IconName } from "./icons";

export function LegalSection({ icon, title, children }: { icon: IconName; title: string; children: ReactNode }) {
  return (
    <section className="legal-sec">
      <h2>
        <Icon name={icon} size={17} /> {title}
      </h2>
      <div className="legal-b">{children}</div>
    </section>
  );
}

/** The marker for text only the legal team may write. Nothing here is a legal promise. */
export function LegalPending({ marker, what }: { marker: string; what: string }) {
  return (
    <p className="legal-pending" role="note">
      <Icon name="alert" size={15} />
      <span>
        <b>{marker}.</b> The formal {what} has not been written yet. This page only describes what the
        software does.
      </span>
    </p>
  );
}
