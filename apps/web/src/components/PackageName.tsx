import { REGISTRIES, type Registry } from "@/lib/packages";

const input = "rounded border px-2 py-1 text-sm";

/** Python or JavaScript, and the name of the package. */
export default function PackageName({
  registry,
  setRegistry,
  name,
  setName,
  label,
  required = true,
}: {
  registry: Registry;
  setRegistry: (registry: Registry) => void;
  name: string;
  setName: (name: string) => void;
  label: string;
  required?: boolean;
}) {
  const example = registry === "npm" ? "express" : "httpx";
  return (
    <>
      <select
        value={registry}
        onChange={(e) => setRegistry(e.target.value as Registry)}
        aria-label="Kind of package"
        className={input}
      >
        {REGISTRIES.map((r) => (
          <option key={r.value} value={r.value}>
            {r.label}
          </option>
        ))}
      </select>
      <input
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder={required ? `Package, e.g. ${example}` : "Package (optional)"}
        aria-label={label}
        maxLength={registry === "npm" ? 58 : 62}
        required={required}
        className={`w-44 ${input}`}
      />
    </>
  );
}
