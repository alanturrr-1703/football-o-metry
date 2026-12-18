const dateFormat = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

export function formatDate(isoDate) {
  return dateFormat.format(new Date(`${isoDate}T00:00:00Z`));
}

export function formatKickoff(kickoff) {
  return kickoff ? kickoff.slice(0, 5) : "";
}

export function hasScore(match) {
  return match.homeScore !== null && match.awayScore !== null;
}

/** "home", "away", "draw" or null, counting penalties when level. */
export function winner(match) {
  if (!hasScore(match)) return null;
  if (match.homeScore !== match.awayScore) {
    return match.homeScore > match.awayScore ? "home" : "away";
  }
  if (match.penaltyHomeScore !== null && match.penaltyHomeScore !== match.penaltyAwayScore) {
    return match.penaltyHomeScore > match.penaltyAwayScore ? "home" : "away";
  }
  return "draw";
}

export const numberFormat = new Intl.NumberFormat();

// Sources write stages as "knockout_stage", "final" or "Group B"; show them
// as words with a leading capital.
export function stageLabel(stage) {
  if (!stage) return "";
  const words = stage.replace(/_/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
