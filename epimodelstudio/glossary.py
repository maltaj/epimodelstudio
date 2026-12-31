"""Plain-language definitions of the terms the reports use, with a formal definition and a source for each.

Every entry: term, short (one sentence), example, matters (why it matters in a report from this tool), formal (the precise statement),
refs (where the formal definition comes from). English only. The wording is tied to what the engine actually does: for example the
entry for a trust label says only what that label guarantees. References are given as author, year, title, venue and should be
re-checked against the originals before a release.
"""
H = "Hethcote (2000), The Mathematics of Infectious Diseases, SIAM Review 42(4), 599-653"
VW = "van den Driessche & Watmough (2002), Reproduction numbers and sub-threshold endemic equilibria for compartmental models of disease transmission, Mathematical Biosciences 180, 29-48"
DHM = "Diekmann, Heesterbeek & Metz (1990), On the definition and the computation of the basic reproduction ratio R0 in models for infectious diseases in heterogeneous populations, Journal of Mathematical Biology 28, 365-382"
CCS = "Castillo-Chavez & Song (2004), Dynamical models of tuberculosis and their applications, Mathematical Biosciences and Engineering 1(2), 361-404"
CCFH = "Castillo-Chavez, Feng & Huang (2002), On the computation of R0 and its role on global stability, in Mathematical Approaches for Emerging and Reemerging Infectious Diseases: An Introduction, Springer (IMA Volumes 125), 229-250"
BCF = "Brauer, Castillo-Chavez & Feng (2019), Mathematical Models in Epidemiology, Springer"
KR = "Keeling & Rohani (2008), Modeling Infectious Diseases in Humans and Animals, Princeton University Press"
AM = "Anderson & May (1991), Infectious Diseases of Humans: Dynamics and Control, Oxford University Press"
KM = "Kermack & McKendrick (1927), A contribution to the mathematical theory of epidemics, Proceedings of the Royal Society A 115, 700-721"
FEH = "Fine, Eames & Heymann (2011), Herd immunity: a rough guide, Clinical Infectious Diseases 52(7), 911-916"
HSW = "Heffernan, Smith & Wahl (2005), Perspectives on the basic reproductive ratio, Journal of the Royal Society Interface 2, 281-293"
MBH = "McCallum, Barlow & Hone (2001), How should pathogen transmission be modelled?, Trends in Ecology & Evolution 16, 295-300"
HUR = "Hurwitz (1895), Ueber die Bedingungen, unter welchen eine Gleichung nur Wurzeln mit negativen reellen Theilen besitzt, Mathematische Annalen 46, 273-284"
LAS = "LaSalle (1976), The Stability of Dynamical Systems, SIAM"
STR = "Strogatz (2015), Nonlinear Dynamics and Chaos, 2nd ed., Westview Press"
HKW = "Hassard, Kazarinoff & Wan (1981), Theory and Applications of Hopf Bifurcation, Cambridge University Press"
CHC = "Chitnis, Hyman & Cushing (2008), Determining important parameters in the spread of malaria through the sensitivity analysis of a mathematical model, Bulletin of Mathematical Biology 70, 1272-1296"
SMI = "Smith et al. (2012), Ross, Macdonald, and a theory for the dynamics and control of mosquito-transmitted pathogens, PLoS Pathogens 8(4), e1002588"
TOOL = "This tool's trust rules (documented in the report's computational-verification section)"


TECHNICAL = {"ngm", "routh_hurwitz", "lyapunov"}      # shown only in the report views that carry derivations (Mathematics, Everything)


def _e(id, term, short, example, matters, formal, *refs):
    return dict(id=id, term=term, short=short, example=example, matters=matters, formal=formal, refs=list(refs),
                level="technical" if id in TECHNICAL else "plain")


GLOSSARY = [
    # ---- model basics
    _e("compartment", "Compartment", "A group of individuals who are treated alike in the model, such as Susceptible, Infected or Recovered.",
       "In an SIR model everyone is in exactly one of three compartments, and the model tracks how many people are in each.",
       "Every result is about the numbers in the compartments you drew.",
       "A state variable x_i(t) of the ODE system dx/dt = f(x), the number (or fraction) of individuals in class i at time t.", H, BCF),
    _e("flow", "Flow (and its rate)", "A movement of individuals from one compartment to another, or in from or out to the outside, written as a rate.",
       "The flow from S to I with rate beta*S*I/N is how new infections are created.",
       "The report's equations are exactly the sum of the flows into each compartment minus the flows out.",
       "A term in dx_i/dt: a rate function r(x, p) removed from the source compartment and added to the target (or to or from 'outside').", BCF),
    _e("parameter", "Parameter", "A fixed number in the model, such as a transmission rate or a recovery rate, that you can change between runs.",
       "gamma = 0.1 per day means about a tenth of infected people recover each day.",
       "Results hold at the parameter values you entered; the report states them, and the analysis can also be done for unspecified values symbolically.",
       "An element of the vector p in dx/dt = f(x; p), constant in time.", KR),
    _e("open_closed", "Open vs closed population", "A closed population has no births, deaths or migration, so the total stays constant. An open one has them.",
       "A closed SIR model for a short outbreak, versus an SEIR model with births and deaths for a disease that circulates for years.",
       "A closed model has a whole line of disease-free states instead of one, and the long-run result depends on the starting numbers.",
       "Closed: the sum of the compartments has derivative zero. Open: births, deaths or migration make the total vary.", H),
    _e("demography", "Demography (births and deaths)", "Natural births and deaths in the population, not caused by the disease.",
       "A birth rate that adds new susceptible people each year makes it possible for a disease to return.",
       "With demography the infection can settle at a steady level (endemic); without it, an epidemic burns out.",
       "Recruitment (inflow) and natural-death terms in the equations, independent of infection.", AM, H),
    _e("infected_compartment", "Infected compartment", "A compartment holding people who carry the infection, marked as such in the model.",
       "In an SEIR model the Exposed and Infectious compartments are infected; Susceptible and Recovered are not.",
       "R0 and the disease-free stability test are computed from the infected compartments only, so marking them correctly matters.",
       "The subset of compartments whose dynamics are linearised at the disease-free equilibrium in the next-generation method.", VW),
    _e("vector_host", "Vector and host", "In a vector-borne disease, the host is the species that gets ill (people) and the vector carries the infection between hosts (mosquitoes).",
       "In malaria models people are hosts and mosquitoes are vectors; each has its own compartments and its own population size.",
       "Host-vector models have two populations, so the tool treats each one's total separately, and R0 involves a full human-vector-human cycle.",
       "A model with two interacting populations in which transmission occurs only between the two types.", SMI),

    # ---- transmission
    _e("force_of_infection", "Force of infection", "The rate at which one susceptible person becomes infected.",
       "If an infected fraction I/N of the population is met at contact rate beta, the force of infection is beta*I/N.",
       "It is the transmission term of the model, and it is what the 'new infection' arrows carry.",
       "lambda(t) such that the per-capita infection rate of a susceptible is lambda(t).", KR, H),
    _e("incidence", "Mass-action vs standard incidence", "Two ways to write transmission: mass-action assumes contacts grow with population size, standard incidence assumes each person makes a fixed number of contacts.",
       "Mass-action: new infections = beta*S*I. Standard incidence: new infections = beta*S*I/N.",
       "The choice can change the result: for example, a malaria model with partial immunity shows backward bifurcation with standard incidence and not with mass-action.",
       "Mass-action: beta*S*I. Standard (frequency-dependent): beta*S*I/N.", MBH, KR),
    _e("r0", "Basic reproduction number (R0)", "The average number of people one infected person infects in a population where everyone is susceptible.",
       "R0 = 3 means one case causes about three new cases at the start.",
       "R0 below 1 means a small outbreak dies out; above 1 it can grow. With a backward bifurcation, being below 1 is not always enough to be safe.",
       "The spectral radius of the next-generation matrix F V^-1 evaluated at the disease-free equilibrium.", DHM, VW, HSW),
    _e("ngm", "Next-generation matrix", "A table that records, for each type of infected person, how many new infected people of each type they cause over their infectious life.",
       "In an SEIR model with a latent stage it combines the chance of surviving the latent stage with the time spent infectious.",
       "The report shows the matrices F (new infections) and V (transitions) so you can check how R0 was obtained.",
       "K = F V^-1, where F holds the rates of appearance of new infections and V the rates of transfer between infected classes.", VW, DHM),
    _e("re", "Effective reproduction number (Re)", "The average number of people one infected person infects now, when part of the population is already immune.",
       "If R0 = 3 and a third of the population is immune, Re is about 2 in a simple model.",
       "Re tells whether the epidemic is currently growing; a control measure works when it pushes Re below 1.",
       "R0 evaluated with the susceptible fraction at the current state (for simple homogeneous models, R0 * S/N).", AM, KR),
    _e("herd_immunity", "Herd-immunity threshold", "The share of the population that must be immune so that an outbreak cannot grow.",
       "With R0 = 4 in the simplest model, 75% must be immune (1 - 1/R0).",
       "The tool reports the threshold computed for your model where it can; the simple formula is only a guide because real populations mix unevenly.",
       "The immune fraction p at which Re = 1; for the simplest homogeneous model p = 1 - 1/R0.", FEH, AM),

    # ---- equilibria and stability
    _e("dfe", "Disease-free equilibrium (DFE)", "A steady state in which nobody is infected.",
       "In an open SIR model it is S equal to the population's natural size, I = 0, R = 0.",
       "R0 and local stability are judged at this state: if it is stable, a small introduction of infection dies out.",
       "An equilibrium x* of dx/dt = f(x) with all infected compartments equal to zero.", H, VW),
    _e("endemic", "Endemic equilibrium", "A steady state in which the infection stays in the population at a constant level.",
       "A disease that circulates for years at a roughly constant number of cases.",
       "The report finds the endemic states, says whether each exists and whether it is stable, and may find more than one.",
       "An equilibrium with at least one infected compartment positive.", H, BCF),
    _e("local_stability", "Local stability", "A steady state is locally stable if small disturbances die away and the system returns to it.",
       "A few infected people arrive in a DFE-stable population and the disease disappears again.",
       "It only speaks about small disturbances near the steady state, not about every possible starting situation.",
       "All eigenvalues of the Jacobian at the equilibrium have negative real part (asymptotic stability).", H, STR),
    _e("routh_hurwitz", "Routh-Hurwitz criterion", "A test on the coefficients of a polynomial that tells whether all its roots have negative real parts, without computing the roots.",
       "For a 3-compartment infected system it gives a short list of inequalities on the parameters that guarantee stability.",
       "It is how the report proves local stability symbolically when the system is small enough; for larger systems the tool uses numbers and says so.",
       "For p(s) = s^n + a1 s^(n-1) + ... + an, all roots lie in the left half-plane iff the leading principal minors of the Hurwitz matrix are positive.", HUR, BCF),
    _e("global_stability", "Global stability", "A steady state is globally stable if the system ends up there from every starting state, not just from nearby ones.",
       "Whatever the initial numbers of cases, the epidemic ends at the same state.",
       "Global stability is hard to prove. The tool states it as derived only when a known criterion applies; otherwise the report gives numerical evidence and says it is not a proof.",
       "The equilibrium attracts every solution that starts in the feasible region.", CCFH, LAS),
    _e("lyapunov", "Lyapunov function", "A function that keeps decreasing along every solution and bottoms out at a steady state, which proves that state is stable.",
       "A 'bowl-shaped' energy-like quantity that the epidemic always rolls down.",
       "The tool can check a Lyapunov function you supply and says what it found; it does not invent one for an arbitrary model.",
       "A function V >= 0, zero only at the equilibrium, with dV/dt <= 0 along solutions (LaSalle's principle handles the case dV/dt = 0 on a set).", LAS, STR),

    # ---- bifurcations
    _e("bifurcation", "Bifurcation", "A parameter value at which the long-run behaviour of the model changes in kind.",
       "As a transmission rate rises past a critical value, a disease-free state turns unstable and an endemic state appears.",
       "The report points out bifurcations because they show where small changes in a parameter change the outcome.",
       "A qualitative change in the phase portrait as a parameter crosses a critical value.", STR, BCF),
    _e("backward_bifurcation", "Backward bifurcation", "A situation where an endemic state exists even though R0 is below 1.",
       "In some tuberculosis and malaria models, driving R0 just under 1 is not enough; a disease already present can persist.",
       "When it occurs, the report says that 'R0 below 1' does not guarantee elimination and gives the lower threshold where it applies.",
       "At R0 = 1 the bifurcating branch of endemic equilibria points toward R0 < 1 (coefficient a > 0 in the Castillo-Chavez-Song theorem).", CCS, VW),
    _e("bistability", "Bistability", "Two different stable outcomes exist under the same parameters, and the starting state decides which one the system reaches.",
       "A population with the disease-free state and an endemic state both stable: a small outbreak dies out but a large one persists.",
       "It often comes with backward bifurcation, and it means a model run from one starting point alone can mislead.",
       "Two locally asymptotically stable equilibria (or attractors) coexisting for the same parameter values.", CCS, STR),
    _e("hopf", "Hopf bifurcation", "A parameter value at which a steady state loses stability and the numbers begin to oscillate in a cycle.",
       "A disease whose cases rise and fall in regular waves instead of settling to a constant.",
       "The tool finds candidate values by scanning, which is numerical evidence; it does not compute whether the cycle is stable or how large it is.",
       "A pair of complex-conjugate eigenvalues of the Jacobian crosses the imaginary axis at nonzero speed.", HKW, STR),

    # ---- outcomes
    _e("final_size", "Final size (total infections)", "How many people in total are infected over the whole epidemic.",
       "In a closed outbreak of 1000 people, a final size of 600 means 60% were infected at some point.",
       "The tool reports it from the simulation, checked against a second integrator, and for the simplest closed models against the final-size equation.",
       "The limiting value of the cumulative number of infections as t grows; for the closed SIR model it solves ln(S0/S_inf) = R0 (1 - S_inf/N).", KM, H),
    _e("peak", "Epidemic peak", "The largest number of people infected at one time, and when it happens.",
       "A peak of 120 infected people on day 38.",
       "It decides how much health-system capacity the outbreak needs; the report gives the time and size of the peak.",
       "The maximum over time of the infected compartments' total.", KR),
    _e("sensitivity", "Sensitivity analysis", "A study of how much a result changes when one parameter changes.",
       "R0 is twice as sensitive to the transmission rate as to the recovery rate.",
       "It shows which parameters are worth measuring carefully or targeting with control measures.",
       "The normalised sensitivity index of a quantity Q to a parameter p is (dQ/dp) * p / Q.", CHC),

    # ---- trust
    _e("trust_labels", "DERIVED / CHECKED NUMERICALLY / NOT DECIDED", "Every statement in a report carries one of three labels that say how sure the tool is.",
       "DERIVED: derived by algebra or a named theorem whose conditions were checked. CHECKED NUMERICALLY: computed at your parameter values, not a proof. NOT DECIDED: the tool could not decide it.",
       "Numerical evidence is never shown as proof. If one of the tool's own cross-checks fails, the affected statements are downgraded to NOT DECIDED.",
       "DERIVED requires a symbolic derivation or an applicable theorem with its assumptions checked and no failed cross-check; the other two labels carry no such guarantee.", TOOL),
    _e("cross_checks", "Independent cross-checks", "Automatic tests the tool runs on its own results, such as comparing R0 with a separate numerical calculation.",
       "The disease-free point is substituted back into the equations and must give exactly zero change.",
       "Every report lists them with the number that passed, and a failure puts a warning first.",
       "Checks run at 12 random parameter sets with fixed seeds: equilibrium residual, R0 formula against the spectral radius, threshold sign, Hurwitz verdict against eigenvalues, Jacobian against finite differences.", TOOL),

    # ---- fitting to data
    _e("estimated", "ESTIMATED", "The label for values chosen so that the model matches a set of data, under a stated observation model.",
       "A transmission rate fitted to 12 weekly counts is ESTIMATED at 0.40, with an interval; the label says how it was obtained, not that it is the true rate.",
       "It says how well the model matches these data, not that the model is true or that the data are complete. If any check on the fit fails, or the fit was stopped before it finished, the label is NOT DECIDED instead.",
       "A maximum-likelihood point estimate of the fitted quantities, with profile-likelihood intervals, where the checks listed in the fit record passed.", TOOL),
    _e("profile_interval", "Profile-likelihood interval", "A range of values for one fitted quantity that the data do not rule out, found by fixing it and refitting the others.",
       "If beta runs from 0.39 to 0.41 before the fit becomes clearly worse, that is its 95 % interval.",
       "A side that the data do not bound is reported as not determined, with no number. With few observations the interval can be somewhat too narrow.",
       "The set of values theta_i for which twice the drop of the profile log-likelihood from its maximum is below the chi-square quantile with one degree of freedom (3.84 for 95 %).", 'Raue et al. (2009), Structural and practical identifiability analysis of partially observed dynamical models by exploiting the profile likelihood, Bioinformatics 25(15), 1923-1929'),
    _e("fit_band", "Uncertainty band", "The lowest and highest expected curve over parameter sets that the data still allow.",
       "The shaded band around a fitted epidemic curve.",
       "The darker band is not a prediction interval for the data: many observed points can lie outside it, because it leaves out observation noise. The lighter band behind it adds that noise and says where new data like these could fall; it is approximate and has no guaranteed coverage.",
       "The pointwise minimum and maximum of the model's expected value over parameter sets sampled from the joint likelihood region.", TOOL),
    _e("identifiability", "Identifiability", "Whether the data can tell apart the quantities being fitted: if two combinations give the same curve, the data cannot choose between them.",
       "If a reporting fraction and the initial number infected only ever appear as their product, any pair with the same product fits equally well.",
       "The test in this tool is local and generic: it looks for combinations the data cannot separate at the points tried. It is not a proof, it does not cover noise parameters, and a clean result does not mean narrow intervals.",
       "The sensitivity matrix of the log expected values with respect to the fitted quantities, on the optimiser's search scale, at the fitted values and at random points inside the bounds; a smallest-to-largest singular value ratio below 1e-5 marks a confounded combination.", 'Raue et al. (2009), Structural and practical identifiability analysis of partially observed dynamical models by exploiting the profile likelihood, Bioinformatics 25(15), 1923-1929'),
]

# which terms explain which kind of statement in the plain-language findings
RELATED = dict(
    spread=["r0", "ngm", "dfe", "local_stability", "routh_hurwitz", "infected_compartment"],
    growth=["r0"], speed=["r0"],
    attack=["final_size"], peak=["peak"],
    longrun=["endemic", "local_stability", "global_stability", "open_closed"],
    bifurcation=["backward_bifurcation", "bistability", "bifurcation"],
    hopf=["hopf", "bifurcation"],
    herd=["herd_immunity", "re"],
    sensitivity=["sensitivity"],
)

BY_ID = {e["id"]: e for e in GLOSSARY}


def entries(ids=None, level=None):
    out = [BY_ID[i] for i in (ids if ids is not None else [e["id"] for e in GLOSSARY])]
    return [e for e in out if level is None or e["level"] == level]


def terms_for(key):
    return list(RELATED.get(key, []))
