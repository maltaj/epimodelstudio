import { useEffect, useState } from "react";

/** A number field that lets you type freely ("0.", "-", "1e-") and only reports complete numbers. */
export default function NumberInput({ value, onCommit, label, min, allowEmpty = false, ...rest }) {
  const [text, setText] = useState(value === "" || value === undefined ? "" : String(value));
  const [focused, setFocused] = useState(false);
  useEffect(() => {
    if (!focused) setText(value === "" || value === undefined ? "" : String(value));
  }, [value, focused]);
  const parsed = text.trim() === "" ? (allowEmpty ? "" : null) : Number(text);
  const bad = parsed === null || (parsed !== "" && (!Number.isFinite(parsed) || (min !== undefined && parsed < min)));
  return (
    <input
      {...rest}
      type="text"
      inputMode="decimal"
      aria-label={label}
      aria-invalid={bad}
      className={"num" + (bad ? " bad" : "")}
      value={text}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      onChange={(e) => {
        setText(e.target.value);
        const t = e.target.value.trim();
        const n = t === "" ? (allowEmpty ? "" : null) : Number(t);
        if (n !== null && (n === "" || (Number.isFinite(n) && (min === undefined || n >= min)))) onCommit(n);
      }}
    />
  );
}
