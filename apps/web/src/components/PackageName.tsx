import { Field, input } from "@/components/kit";
import { REGISTRIES, type Registry } from "@/lib/packages";

/** Python or JavaScript, the name of the package, and what is asked beside it. */
export default function PackageName({
  registry,
  setRegistry,
  name,
  setName,
  required = true,
  children,
}: {
  registry: Registry;
  setRegistry: (registry: Registry) => void;
  name: string;
  setName: (name: string) => void;
  required?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label="Made for">
        <select
          value={registry}
          onChange={(e) => setRegistry(e.target.value as Registry)}
          className={input}
        >
          {REGISTRIES.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
      </Field>
      <Field label={required ? "Package" : "Package (optional)"}>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={registry === "npm" ? "express" : "httpx"}
          maxLength={registry === "npm" ? 58 : 62}
          required={required}
          autoCapitalize="none"
          spellCheck={false}
          className={input}
        />
      </Field>
      {children}
    </div>
  );
}
