export type GuideRole = "admin" | "rescue_member" | "shelter_manager" | "citizen";

export interface GuideLink {
  label: string;
  href: string;
  roles?: GuideRole[];
}

export interface GuideEntry {
  id: string;
  title: string;
  answer: string;
  phrases: string[];
  keywords: string[];
  links: GuideLink[];
  roles?: GuideRole[];
}

export interface GuideReply {
  text: string;
  links: GuideLink[];
  roleNote?: string;
}

export const QUICK_PROMPTS: string[] = [
  "Where do I report an emergency?",
  "How do I track my report?",
  "Where is the live satellite map?",
  "Where are shelters & low-stock alerts?",
  "How do I export CSV analytics?",
  "Where is the rescue team portal?",
];

export const SITE_GUIDE_ENTRIES: GuideEntry[] = [
  {
    id: "report",
    title: "Public Emergency Reporting",
    answer:
      "Go to the Report Emergency portal (/report) — no login required. Choose a disaster category, describe the emergency, add people affected and urgent flags (trapped, medical, food/water), optionally attach a photo, and set location using browser GPS or by clicking the map. After submitting, save your tracking code (CG-YYYY-XXXXXXXXXXXX).",
    phrases: [
      "report an emergency",
      "report emergency",
      "submit a report",
      "file a report",
      "report flood",
      "report fire",
      "upload photo",
      "attach image",
      "set gps",
      "pin location",
      "where do i report",
      "how to report",
    ],
    keywords: [
      "report",
      "submit",
      "emergency",
      "citizen",
      "photo",
      "image",
      "upload",
      "gps",
      "pin",
      "location",
      "form",
      "flood",
      "cyclone",
      "earthquake",
      "landslide",
      "trapped",
      "medical",
      "help",
    ],
    links: [{ label: "Open /report", href: "/report" }],
  },
  {
    id: "track",
    title: "Track Report Status",
    answer:
      "Open the Status Tracker (/track) and enter your tracking ID (for example, CG-2026-XXXXXXXXXXXX). For privacy, public tracking shows only the tracking code, current status, priority level, and public timeline timestamps — no free-text notes, descriptions, or contact info.",
    phrases: [
      "track my report",
      "track a report",
      "check status",
      "report status",
      "tracking code",
      "tracking id",
      "where is my report",
      "where to track",
      "my complaint",
      "status timeline",
    ],
    keywords: ["track", "tracker", "status", "code", "id", "timeline", "update", "privacy", "cg-"],
    links: [{ label: "Open /track", href: "/track" }],
  },
  {
    id: "login",
    title: "Sign In & Accounts",
    answer:
      "Sign in at /login using your assigned CrisisGrid email and password. When demo mode is enabled, quick prefill buttons help fill the email for the three demo roles (Admin, Rescue Team Member, Shelter Manager). Public citizens do not need to sign in to report or track an incident.",
    phrases: [
      "sign in",
      "log in",
      "login",
      "demo account",
      "demo login",
      "switch role",
      "switch account",
      "change user",
      "can't access",
      "access restricted",
      "permission denied",
    ],
    keywords: ["login", "signin", "sign", "auth", "account", "password", "role", "permission", "demo", "403", "401"],
    links: [{ label: "Open /login", href: "/login" }],
  },
  {
    id: "command",
    title: "Command Centre Overview",
    answer:
      "The Command Centre (/command) is the main operations dashboard showing compact KPIs, the interactive map, the live priority queue, rescue team availability, shelter occupancy, and resource shortage alerts. You can also simulate demo incidents when demo mode is enabled.",
    phrases: [
      "command center",
      "command centre",
      "main dashboard",
      "overview",
      "kpi",
      "live feed",
      "simulate incident",
      "demo simulator",
      "where is dashboard",
    ],
    keywords: ["command", "dashboard", "overview", "home", "kpi", "stats", "queue", "feed", "simulate", "reset"],
    links: [{ label: "Open /command", href: "/command", roles: ["admin", "rescue_member", "shelter_manager"] }],
    roles: ["admin", "rescue_member", "shelter_manager"],
  },
  {
    id: "incidents",
    title: "Incidents, Verification & Dispatch",
    answer:
      "Go to /command/incidents to view the priority-first incident queue, search or filter by category/status/priority/duplicates, open an incident dossier, review AI triage factors and nearby satellite hotspots, verify or reject reports, override priority (with a reason), add internal notes, and approve rescue team dispatch (Admin only).",
    phrases: [
      "verify incident",
      "verify report",
      "override priority",
      "change priority",
      "assign team",
      "dispatch team",
      "duplicate report",
      "possible duplicate",
      "internal notes",
      "incident details",
      "incident dossier",
      "reject report",
      "incident list",
      "search incident",
    ],
    keywords: [
      "incident",
      "incidents",
      "dossier",
      "verify",
      "verification",
      "override",
      "priority",
      "duplicate",
      "duplicates",
      "assign",
      "dispatch",
      "notes",
      "reject",
      "filter",
      "search",
      "queue",
    ],
    links: [
      { label: "Open /command/incidents", href: "/command/incidents", roles: ["admin", "rescue_member", "shelter_manager"] },
    ],
    roles: ["admin", "rescue_member", "shelter_manager"],
  },
  {
    id: "map",
    title: "Disaster Map & Satellite Layers",
    answer:
      "Open /command/map for the interactive Leaflet map with Dark, Street (OpenStreetMap), and Satellite basemaps. Use the Layers control to toggle citizen incidents, flood extent, fire/thermal hotspots, rescue teams, shelters, and hospitals. Live NASA FIRMS thermal anomalies are clearly separated from simulated demo hotspots, alongside the advisory Incident–Hotspot Spatial Proximity panel (5 km / 72h window, powered by PostGIS ST_DWithin in production).",
    phrases: [
      "satellite map",
      "live satellite",
      "disaster map",
      "nasa firms",
      "fire hotspot",
      "thermal anomaly",
      "flood extent",
      "map layers",
      "toggle layer",
      "hotspot proximity",
      "postgis correlation",
      "live vs demo",
      "where is map",
    ],
    keywords: [
      "map",
      "satellite",
      "firms",
      "nasa",
      "hotspot",
      "hotspots",
      "fire",
      "thermal",
      "flood",
      "layer",
      "layers",
      "leaflet",
      "basemap",
      "postgis",
      "correlation",
      "proximity",
      "sentinel",
      "bhuvan",
      "hospital",
    ],
    links: [{ label: "Open /command/map", href: "/command/map", roles: ["admin", "rescue_member", "shelter_manager"] }],
    roles: ["admin", "rescue_member", "shelter_manager"],
  },
  {
    id: "teams",
    title: "Rescue Team Management",
    answer:
      "Administrators manage rescue teams at /command/teams — register new teams, view capabilities (flood rescue, medical, fire, evacuation, search & rescue, relief), check availability (available / deployed / standby / offline), and review active assignments. To dispatch a team to an incident, open that incident's dossier in /command/incidents.",
    phrases: [
      "rescue teams",
      "register team",
      "add team",
      "create team",
      "team availability",
      "team capabilities",
      "manage teams",
      "where are teams",
    ],
    keywords: ["team", "teams", "ndrf", "sdrf", "register", "capability", "capabilities", "availability", "unit", "units"],
    links: [
      { label: "Open /command/teams", href: "/command/teams", roles: ["admin", "rescue_member", "shelter_manager"] },
      { label: "Assign via /command/incidents", href: "/command/incidents", roles: ["admin"] },
    ],
    roles: ["admin", "rescue_member", "shelter_manager"],
  },
  {
    id: "rescue",
    title: "Rescue Team Field Portal",
    answer:
      "Rescue team members use /rescue to view only incidents assigned to their unit, update progress (acknowledged, en route, on site), add field notes, share active browser GPS coordinates, and mark incidents resolved with resolution notes.",
    phrases: [
      "rescue portal",
      "my assignments",
      "assigned incidents",
      "field update",
      "mark on site",
      "mark resolved",
      "mark an incident resolved",
      "resolve incident",
      "update progress",
      "field notes",
    ],
    keywords: ["rescue", "assignment", "assignments", "field", "resolve", "resolved", "progress", "mission", "route"],
    links: [{ label: "Open /rescue", href: "/rescue", roles: ["rescue_member", "admin"] }],
    roles: ["rescue_member", "admin"],
  },
  {
    id: "shelters",
    title: "Shelters & Relief Resource Inventory",
    answer:
      "Open /command/shelters to monitor shelter capacity and occupancy, view resource inventory (food, drinking water, medicines, first-aid, blankets, clothing), record incoming/distributed/adjustment stock transactions, and spot low-stock shortage alerts. Shelter managers can only edit their assigned shelter.",
    phrases: [
      "low stock",
      "shortage alert",
      "relief stock",
      "add stock",
      "update occupancy",
      "shelter capacity",
      "food and water",
      "resource inventory",
      "record transaction",
      "where are shelters",
    ],
    keywords: [
      "shelter",
      "shelters",
      "camp",
      "capacity",
      "occupancy",
      "resource",
      "resources",
      "inventory",
      "stock",
      "shortage",
      "food",
      "water",
      "medicine",
      "medicines",
      "blanket",
      "blankets",
      "ration",
      "supplies",
      "transaction",
    ],
    links: [
      { label: "Open /command/shelters", href: "/command/shelters", roles: ["admin", "shelter_manager", "rescue_member"] },
    ],
    roles: ["admin", "shelter_manager", "rescue_member"],
  },
  {
    id: "analytics",
    title: "Analytics, Response Times & CSV Export",
    answer:
      "Go to /command/analytics for live database-computed charts (incident trend, priority breakdown, shelter occupancy vs capacity, relief stock vs thresholds), Avg Dispatch and Avg Resolve response-time KPIs, category/priority/status/district filters, and one-click CSV export (Export CSV button — Admin only).",
    phrases: [
      "export csv",
      "download csv",
      "time to dispatch",
      "time to resolve",
      "response time",
      "analytics report",
      "where are charts",
      "incident trend",
      "resolution rate",
    ],
    keywords: ["analytics", "chart", "charts", "report", "reports", "csv", "export", "download", "trend", "metric", "metrics", "dispatch", "resolve"],
    links: [
      { label: "Open /command/analytics", href: "/command/analytics", roles: ["admin", "shelter_manager"] },
    ],
    roles: ["admin", "shelter_manager"],
  },
  {
    id: "audit",
    title: "Audit Logs & Satellite Provider Status",
    answer:
      "Administrators can inspect the append-only system audit trail (logins, verifications, priority overrides, dispatches, stock transactions, FIRMS syncs) and check external satellite provider adapters (NASA FIRMS, Copernicus CDSE, ISRO/NRSC Bhuvan) at /command/audit.",
    phrases: [
      "audit log",
      "audit logs",
      "activity history",
      "who changed",
      "provider status",
      "satellite adapters",
      "firms sync",
      "copernicus",
      "bhuvan",
    ],
    keywords: ["audit", "log", "logs", "history", "trail", "adapter", "adapters", "provider", "providers", "sync", "cdse", "bhuvan"],
    links: [{ label: "Open /command/audit", href: "/command/audit", roles: ["admin"] }],
    roles: ["admin"],
  },
  {
    id: "ai_rules",
    title: "How AI Triage, Languages & Safety Work",
    answer:
      "CrisisGrid uses an explainable TF-IDF + Logistic Regression baseline plus whole-word priority scoring and duplicate flagging. Reports in fire, trapped person, medical emergency, earthquake, or landslide — or non-English scripts (like Assamese/Hindi) — receive a minimum HIGH priority floor, and non-English or low-confidence reports are flagged for urgent human review. CrisisGrid never auto-dispatches teams or deletes duplicates.",
    phrases: [
      "how does ai work",
      "ai priority",
      "priority score",
      "non english",
      "assamese",
      "hindi",
      "other language",
      "auto dispatch",
      "delete duplicate",
      "low confidence",
      "urgent review",
    ],
    keywords: ["ai", "model", "score", "scoring", "language", "assamese", "hindi", "bengali", "english", "confidence", "safe", "safety", "automatic", "algorithm"],
    links: [
      { label: "Inspect AI in /command/incidents", href: "/command/incidents", roles: ["admin", "rescue_member", "shelter_manager"] },
      { label: "Submit a report at /report", href: "/report" },
    ],
  },
  {
    id: "landing",
    title: "Home & Navigation",
    answer:
      "Visit the CrisisGrid home page (/) to switch quickly between the Public Citizen Portal (/report and /track) and the Operations Command Centre (/login → /command). Inside the Command Centre, use the collapsible sidebar (or the menu button on mobile) to jump between every module.",
    phrases: ["home page", "landing page", "start page", "where is menu", "sidebar", "main page"],
    keywords: ["home", "landing", "menu", "sidebar", "navigation", "start", "back"],
    links: [{ label: "Open Home (/)", href: "/" }],
  },
];

const STOP_WORDS = new Set([
  "the",
  "a",
  "an",
  "is",
  "are",
  "in",
  "on",
  "at",
  "to",
  "for",
  "of",
  "my",
  "me",
  "i",
  "do",
  "does",
  "can",
  "how",
  "what",
  "where",
  "find",
  "get",
  "into",
  "go",
  "open",
  "show",
  "please",
  "website",
  "site",
  "app",
  "page",
]);

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\- ]+/g, " ")
    .split(/\s+/)
    .filter((t) => t.length > 1 && !STOP_WORDS.has(t));
}

function buildRoleNote(entry: GuideEntry, role: GuideRole | null | undefined): string | undefined {
  if (!entry.roles || entry.roles.length === 0) return undefined;
  if (!role) {
    return `Sign in required (${entry.roles.join(" / ")}).`;
  }
  if (!entry.roles.includes(role)) {
    return `Your current role (${role.replace("_", " ")}) does not have access to this page. Required: ${entry.roles.join(" / ")}.`;
  }
  return undefined;
}

export function answerSiteQuery(rawQuery: string, userRole?: GuideRole | null): GuideReply {
  const query = rawQuery.trim();
  if (!query) {
    return {
      text: "Ask me where to find anything in CrisisGrid — for example: \"Where do I report a flood?\", \"Where is the live satellite map?\", or \"How do I export CSV?\"",
      links: [
        { label: "Report Emergency", href: "/report" },
        { label: "Track Report", href: "/track" },
        { label: "Sign In", href: "/login" },
      ],
    };
  }

  const qLower = query.toLowerCase();

  // Friendly greetings
  if (/^(hi|hello|hey|namaste|good\s+(morning|afternoon|evening))\b/.test(qLower) && qLower.split(/\s+/).length <= 4) {
    return {
      text: "Hello! I'm the CrisisGrid Navigation Assistant. Tell me what you're looking for (like reporting an emergency, tracking a code, satellite map, shelters, teams, or analytics) and I'll take you right there.",
      links: [
        { label: "Report Emergency (/report)", href: "/report" },
        { label: "Track Report (/track)", href: "/track" },
        { label: "Command Centre (/command)", href: "/command", roles: ["admin", "rescue_member", "shelter_manager"] },
      ],
    };
  }

  const tokens = tokenize(qLower);
  const scored = SITE_GUIDE_ENTRIES.map((entry) => {
    let score = 0;
    for (const phrase of entry.phrases) {
      if (qLower.includes(phrase)) {
        score += 10 + phrase.split(" ").length * 2;
      }
    }
    for (const tok of tokens) {
      if (entry.keywords.includes(tok)) {
        score += 4;
      } else if (entry.keywords.some((kw) => kw.length >= 4 && (kw.startsWith(tok) || tok.startsWith(kw)))) {
        score += 2;
      }
      if (entry.title.toLowerCase().includes(tok)) {
        score += 2;
      }
    }
    return { entry, score };
  })
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score);

  if (scored.length === 0) {
    return {
      text: "I couldn't match that exact question, so here are the main places in CrisisGrid. Try asking with words like \"report\", \"track\", \"map\", \"satellite\", \"team\", \"shelter\", \"stock\", \"analytics\", \"csv\", \"audit\", or \"login\".",
      links: [
        { label: "Report Emergency (/report)", href: "/report" },
        { label: "Track Report (/track)", href: "/track" },
        { label: "Sign In (/login)", href: "/login" },
        { label: "Command Centre (/command)", href: "/command", roles: ["admin", "rescue_member", "shelter_manager"] },
      ],
    };
  }

  const top = scored[0];
  const secondary = scored[1] && scored[1].score >= Math.max(4, top.score * 0.55) ? scored[1].entry : null;

  const links: GuideLink[] = [...top.entry.links];
  if (secondary) {
    for (const l of secondary.links) {
      if (!links.some((existing) => existing.href === l.href)) {
        links.push(l);
      }
    }
  }

  const text = secondary
    ? `${top.entry.answer}\n\nRelated: ${secondary.title} — ${secondary.links[0]?.href ?? ""}`
    : top.entry.answer;

  return {
    text,
    links: links.slice(0, 3),
    roleNote: buildRoleNote(top.entry, userRole),
  };
}
