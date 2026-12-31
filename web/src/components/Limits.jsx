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
    "Parameter values are used as entered unless a fit to data is run. A fit is a separate step with its own label (see Fitting to data below).",
    "Simulations use fixed numerical tolerances, listed in the reproducibility record. Cross-checks sample parameter values at random with fixed seeds; passing them is evidence, not a proof.",
    "Positivity (compartments staying non-negative) is checked on the boundary of the state space by sampling states. A warning means it was not guaranteed everywhere; no warning is not a proof. A few built-in models have no positivity proof.",
    "Symbolic steps have time limits. On a much slower computer a step could time out and fall back to a numerical method, and the label then changes to CHECKED NUMERICALLY.",
  ]],
  ["Fitting to data", [
    "A fit chooses parameter values that make the model match the data under the stated observation model. It shows how well the model matches these data, not that the model is true or that the data are complete. A fitted value carries the label ESTIMATED; the labels DERIVED, CHECKED NUMERICALLY and NOT DECIDED in a report made with a fit hold at the fitted values only. If a check on the fit fails, or the fit was stopped before it finished, the label is NOT DECIDED.",
    "Intervals are profile-likelihood intervals with a chi-square approximation, one quantity at a time. With few observations they can be somewhat too narrow: in the program's own simulations about 91 to 99 % of intervals held the true value when 95 % was asked for. A side that the data do not bound is reported as not determined, with no number.",
    "The uncertainty band is the lowest and highest expected value over sampled parameter sets inside the joint likelihood region. The darker band is not a prediction interval for the data, and because the sets are sampled it can be somewhat narrow. The lighter band behind it adds the observation noise and shows where new data like these could fall; it is approximate and has no guaranteed coverage. The R0 range is taken over the same sets and is not a profile interval. The R0 row in the estimates table is a profile interval (R0 held fixed, the other quantities re-fitted, chi-square approximation); it needs one fitted quantity that moves R0 in one direction over its bounds, and is missing otherwise.",
    "The identifiability test is local and generic: it looks for combinations of fitted quantities that the data cannot separate at the points tried. It is not a proof of structural identifiability and it does not cover noise parameters. A clean result does not mean narrow intervals.",
    "Not modelled: reporting delays, seasonality (rates that change with the calendar) and fitting several regions together. A fit uses one dataset and one set of series. Month and year are converted to days with mean lengths, with a warning.",
    "Data: only the columns that are mapped are kept. For an incidence series, whether a row's date starts or ends its reporting period must be confirmed, because there is no default. A long-format file is read through a filter and an indicator or a checked sum; a file that needs both a sum and an indicator is not read.",
    "In the Data tab, a file with one row per date and group is read by using one group or by adding the groups up after you confirm they do not overlap. A file with a column that names what each row measures (for example cases and deaths stacked in one column) must be spread into separate columns first.",
    "Time zero is the first date in the file. To start the model earlier, either add a blank first row dated earlier (the model starts there and that row is not compared), or use \u201CWhen the epidemic began\u201D in the Data tab. A fitted start date and the starting number infected trade off in early growth, so fit one and fix the other.",
    "The figure, the full report and the downloads of a fit are kept by the server for a limited time. A saved project or an exported project file keeps the fit record, with the data inside it, but not the report; after opening it, \"Rebuild them from this saved fit\" makes the figure, report and downloads again without fitting (the server checks the record first). The working draft is saved automatically for the model only: use Save or Export project to keep a fit.",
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
