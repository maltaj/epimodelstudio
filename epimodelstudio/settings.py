"""Every numerical setting that can influence a result, in one place. The run record in each report is written from this
module, so what the report says was used is exactly what the code used."""
ENGINE_VERSION = "0.12.0rc1"
REPORT_REVISION = 2          # raise this whenever the wording or layout of the printed results changes, so the server does not reuse older saved results
SCHEMA = "epimodel-model/2"
SCOPES_ACCEPTED = ("population",)        # the model file's "scope"; a missing scope means "population"
SCHEMAS_ACCEPTED = ("epimodel-model/1", "epimodel-model/2")        # v1 files (no units) still load

SIM = dict(method="LSODA", rtol=1e-9, atol=1e-11, points=400)             # time series / phase / sweeps
EQUILIBRIUM = dict(method="LSODA", rtol=1e-10, atol=1e-12, long_run_factor=20, state_floor=1e-12, max_doublings=8, max_evaluations=2_000_000, settle_tol=1e-9, polish_max_move=1e-5, root_finder="scipy.optimize.fsolve", xtol=1e-13)
TIMEOUTS = dict(r0_eigenvalues_s=12, endemic_solve_s=25, endemic_elimination_fraction=0.6, hurwitz_symbolic_s=20, sensitivity_s=10, ngm_symbolic_s=20)
VERIFY = dict(n_param_sets=12, seed=1, spread=0.7, solver_agreement_tol=1e-4, dfe_residual_tol=1e-8, jacobian_tol=1e-5,
              solver_pair_nonstiff=("LSODA", "Radau", "DOP853"), solver_pair_stiff=("LSODA", "Radau", "BDF"), stiffness_threshold=1e3, points=400,
              solver_tols={"LSODA": (1e-9, 1e-11), "Radau": (1e-10, 1e-12), "BDF": (1e-10, 1e-12), "DOP853": (1e-10, 1e-12)})
BIFURCATION = dict(multistart=80, seed=1)
LYAPUNOV_EVIDENCE = dict(samples=3000, trials=40, seed=0)
DATA = dict(max_bytes=2_000_000, max_rows=5000, max_columns=60, max_series=8, max_name=80)      # limits on a data file imported for fitting
FIT = dict(method="LSODA", rtol=1e-8, atol=1e-10, mean_floor=1e-12, regular_spacing_tol=0.15)      # simulation and likelihood used when fitting to data
IDENT = dict(step=4e-3, tol=1e-5, n_points=10, z_low=0.1, z_high=0.9, edge=0.02, min_valid_points=3, consistency_tol=1e-2)      # local identifiability test of a fit (fit_ident)
FITJOB = dict(default_budget_s=1800, min_budget_s=60, max_budget_s=7200, report_reserve_s=300, shares=dict(fit=0.35, profile=0.35, region=0.15, identifiability=0.05),
              level=(0.5, 0.999), n_sets=(10, 1000), ident_points=(3, 50), preview_rows=8, max_group_values=60)      # a whole fit as one job (fit_job)
VALIDATION = dict(positivity_samples=200, seed=1, flux_sign_samples=30, flux_sign_seed=0)

# outcome measures (growth rate, peak, total infections, herd-immunity threshold)
METRICS = dict(growth_seed_scale=1e-9, growth_factor=1e3, growth_tol=0.01, growth_min_rate=1e-6,
               peak_points=4001, peak_agree_tol=1e-4, attack_agree_tol=1e-4, finished_fraction=1e-3,
               interior_peak_tol=1e-6, hit_check_tol=1e-6)
