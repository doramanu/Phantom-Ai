/** The API writes a JavaScript package with "npm:" in front, and a Python one without. */
const NPM = "npm:";

export type Registry = "pypi" | "npm";

export const REGISTRIES: { value: Registry; label: string }[] = [
  { value: "pypi", label: "Python (PyPI)" },
  { value: "npm", label: "JavaScript (npm)" },
];

export const registryOf = (name: string): Registry =>
  name.startsWith(NPM) ? "npm" : "pypi";

export const plainName = (name: string) =>
  name.startsWith(NPM) ? name.slice(NPM.length) : name;

/** Someone may also type "npm:react" into the field. */
export const fullName = (registry: Registry, name: string) =>
  registry === "npm" ? NPM + plainName(name.trim()) : name.trim();
