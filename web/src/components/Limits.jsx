/** What the results do and do not cover. Static text, written to match what the program actually does. */
const SECTIONS = [
  ["What the three labels mean", [
    "DERIVED: derived by algebra or by a named theorem whose conditions were checked, for the model exactly as drawn.",
    "CHECKED NUMERICALLY: computed at the parameter values entered, with the checks listed in the report. It is evidence at those values, not a proof for other values.",
    "NOT DECIDED: the program could not settle the question, or one of its own cross-checks failed, so the statement was downgraded.",
    "A label speaks about the mathematics of the model as written. It does not say that the model matches the real disease or population.",
  ]],
  ["What kind of model this is", [
    "Deterministic models of a whole population, written as ordinary differential equations. Compartments are treated as well mixed and quantities as continuous.",
    "Chance effects in small populations (for example early extinction), spatial structure, contact networks and individual differences are outside this analysis unless they are built in as extra compartments.",
    "Rate expressions can use compartments, parameters and N. They have no time variable, so rates that change with the calendar are not expressed directly.",
  ]],
  ["Numbers and checks", [
    "Parameter values are used as entered. The program does not fit them to data.",
    "Simulations use fixed numerical tolerances, listed in the reproducibility record. Cross-checks sample parameter values at random with fixed seeds; passing them is evidence, not a proof.",
    "Positivity (compartments staying non-negative) is checked on the boundary of the state space by sampling states. A warning means it was not guaranteed everywhere; no warning is not a proof. A few built-in models have no positivity proof.",
    "Symbolic steps have time limits. On a much slower computer a step could time out and fall back to a numerical method, and the label then changes to CHECKED NUMERICALLY.",
  ]],
  ["Models taken from papers", [
    "A built-in model follows the paper named in its Source tab. Read that entry for what is stated in the paper and what was chosen when building it, and compare it with the original before relying on it.",
    "The Advisor suggests starting models from a few answers. It is a starting point, not a recommendation about a particular outbreak, and the results are not medical or policy advice.",
  ]],
  ["Where your work is kept", [
    "Saved projects and the working draft live in this browser, at this exact address (including the port). They are not backed up. Use File > Export project to keep a copy as a file.",
  ]],
];

export default function Limits() {
  return (
    <div className="limits">
      <p className="hint">What the results do and do not cover. The report carries the details for each analysis.</p>
      {SECTIONS.map(([title, items]) => (
        <section key={title}>
          <h4>{title}</h4>
          <ul>{items.map((t) => <li key={t}>{t}</li>)}</ul>
        </section>
      ))}
    </div>
  );
}
