import { useState } from "react";
import { logoUrl } from "../api.js";

function initials(name) {
  const words = name.replace(/[^\p{L}\p{N} ]/gu, "").split(/\s+/).filter(Boolean);
  return (words.length > 1 ? words[0][0] + words[1][0] : (words[0] ?? "?").slice(0, 2)).toUpperCase();
}

export default function TeamBadge({ team, size = 28 }) {
  const [failed, setFailed] = useState(false);
  const src = logoUrl(team);
  const style = { width: size, height: size };

  if (src && !failed) {
    return (
      <img
        className="team-badge"
        src={src}
        alt=""
        loading="lazy"
        style={style}
        onError={() => setFailed(true)}
      />
    );
  }
  return (
    <span
      className="team-badge team-badge--fallback"
      aria-hidden="true"
      style={{ ...style, fontSize: size * 0.4 }}
    >
      {initials(team.name)}
    </span>
  );
}
