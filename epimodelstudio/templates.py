"""Starter models (the questionnaire/advisor will pick from these)."""
from .model import Model, Flow

def sir_demography(beta=0.5, gamma=0.2, mu=0.01):
    return Model("SIR with demography", ["S", "I", "R"], dict(beta=beta, gamma=gamma, mu=mu, Lambda=mu * 1.0),
        [Flow(None, "S", "Lambda"), Flow("S", "I", "beta*S*I", infection=True),
         Flow("I", "R", "gamma*I"), Flow("S", None, "mu*S"), Flow("I", None, "mu*I"), Flow("R", None, "mu*R")],
        ["I"], dict(S=0.99, I=0.01, R=0.0), t_end=400)

def seir_demography(beta=0.6, sigma=0.2, gamma=0.2, mu=0.01):
    return Model("SEIR with demography", ["S", "E", "I", "R"], dict(beta=beta, sigma=sigma, gamma=gamma, mu=mu, Lambda=mu),
        [Flow(None, "S", "Lambda"), Flow("S", "E", "beta*S*I", infection=True), Flow("E", "I", "sigma*E"),
         Flow("I", "R", "gamma*I"), Flow("S", None, "mu*S"), Flow("E", None, "mu*E"),
         Flow("I", None, "mu*I"), Flow("R", None, "mu*R")],
        ["E", "I"], dict(S=0.99, E=0.0, I=0.01, R=0.0), t_end=500)

def sir_closed(beta=0.5, gamma=0.2):
    return Model("SIR (closed)", ["S", "I", "R"], dict(beta=beta, gamma=gamma),
        [Flow("S", "I", "beta*S*I", infection=True), Flow("I", "R", "gamma*I")],
        ["I"], dict(S=0.99, I=0.01, R=0.0), t_end=100)

TEMPLATES = dict(sir_demography=sir_demography, seir_demography=seir_demography, sir_closed=sir_closed)


def sis_vaccination(beta=0.9, gamma=0.3, d=0.02, phi=0.4, sigma=0.3, theta=0.1, alpha=0.0):
    """SIS with leaky vaccine, proportions (N=1). Kribs-Zaleta & Velasco-Hernandez (2000), Math. Biosci. 164:183-201, model (1) (sigma: vaccine
    efficiency multiplier, 0 = perfect, 1 = useless) with the fraction alpha of newborns vaccinated of their Section 3.3 (kappa); also Arino, Cooke,
    van den Driessche & Velasco-Hernandez (2004), eq. (8). The default parameter values are illustrative."""
    return Model("SIS with imperfect vaccination", ["S", "I", "V"],
        dict(beta=beta, gamma=gamma, d=d, phi=phi, sigma=sigma, theta=theta, alpha=alpha),
        [Flow(None, "S", "(1-alpha)*d"), Flow(None, "V", "alpha*d"),
         Flow("S", "I", "beta*S*I", infection=True), Flow("V", "I", "sigma*beta*V*I", infection=True),
         Flow("I", "S", "gamma*I"), Flow("S", "V", "phi*S"), Flow("V", "S", "theta*V"),
         Flow("S", None, "d*S"), Flow("I", None, "d*I"), Flow("V", None, "d*V")],
        ["I"], dict(S=0.9, I=0.1, V=0.0), t_end=600, sweep="beta")


def tb_reinfection(beta=0.5, p=0.09, theta=0.3, sigma=0.05, mu=0.0167, mu_d=0.1, r=2.0, q=0.05,
                   Lambda=100.0, c=60.0, k=0.0002):
    """TB with exogenous reinfection and recurrent TB. Wangari & Stone, PLoS ONE 13(3):e0194256 (2018), Eq. (1)."""
    lam = "c*beta*I/N"
    return Model("TB with reinfection (Wangari-Stone)", ["S", "E", "I", "R"],
        dict(beta=beta, p=p, theta=theta, sigma=sigma, mu=mu, mu_d=mu_d, r=r, q=q, Lambda=Lambda, c=c, k=k),
        [Flow(None, "S", "Lambda"),
         Flow("S", "E", f"(1-q)*{lam}*S", infection=True), Flow("S", "I", f"q*{lam}*S", infection=True),
         Flow("R", "E", f"(1-sigma)*theta*{lam}*R", infection=True), Flow("R", "I", f"sigma*theta*{lam}*R", infection=True),
         Flow("E", "I", f"p*{lam}*E", infection=True), Flow("E", "I", "k*E"),
         Flow("I", "R", "r*I"),
         Flow("S", None, "mu*S"), Flow("E", None, "mu*E"), Flow("I", None, "(mu+mu_d)*I"), Flow("R", None, "mu*R")],
        ["E", "I"], dict(S=Lambda / mu, E=0.0, I=1.0, R=0.0), t_end=1500, sweep="beta")


TEMPLATES.update(sis_vaccination=sis_vaccination, tb_reinfection=tb_reinfection)


def sirs_diff_mortality(beta=0.8, gamma=0.2, mu2=0.05, mu3=0.02, nu=0.0):
    """SIR/SIRS with differential mortality, constant population N=1 (deaths replaced by susceptible births).
    Reduced system (2)/(5) of arXiv 1112.2662 (Korobeinikov-Wake framework). nu=0: SIR; nu>0: SIRS (mu3 -> mu3+nu)."""
    return Model("SIRS with differential mortality", ["S", "I", "R"], dict(beta=beta, gamma=gamma, mu2=mu2, mu3=mu3, nu=nu),
        [Flow("S", "I", "beta*S*I/N", infection=True), Flow("I", "S", "mu2*I"), Flow("I", "R", "gamma*I"),
         Flow("R", "S", "(mu3+nu)*R")], ["I"], dict(S=0.95, I=0.05, R=0.0), t_end=600)


def cholera_two_pathways(bI=0.1, bB=0.01, gamma=0.25, d=0.02, x=0.5, Npop=1.0, second_splitting=False):
    """Cholera with direct (I) and environmental (B) transmission (van den Driessche 2017, Sec. 6.1, after Tien & Earn 2010). This is the special case
    of the Tien & Earn model in which the pathogen decay rate in the water equals the death rate d; the original (cholera_tien_earn) has its own decay rate.
    second_splitting=True also flags shedding (I -> B) as a 'new infection', giving the alternative F, V of the primer."""
    return Model("Cholera, two transmission pathways", ["S", "I", "R", "B"],
        dict(bI=bI, bB=bB, gamma=gamma, d=d, x=x, Npop=Npop),
        [Flow(None, "S", "d*Npop"), Flow("S", "I", "bB*S*B", infection=True), Flow("S", "I", "bI*S*I", infection=True),
         Flow("I", "R", "gamma*I"), Flow(None, "B", "x*I", infection=second_splitting),
         Flow("S", None, "d*S"), Flow("I", None, "d*I"), Flow("R", None, "d*R"), Flow("B", None, "d*B")],
        ["I", "B"], dict(S=Npop, I=0.01, R=0.0, B=0.0), t_end=800)


def anthrax(h_a=0.05, h_c=0.08, a=0.5, b=0.3, g=0.4, d=0.1, t=0.05, k=0.2, r=1.0, K=10.0, second_splitting=False):
    """Anthrax: susceptible hosts S, infected I, spores A, carcasses C (vdD 2017, Sec. 7, after Saad-Roy et al.).
    Signs of the A, C equations reconstructed from the extracted text (decay/transmission terms)."""
    nf = second_splitting
    return Model("Anthrax (hosts, spores, carcasses)", ["S", "I", "A", "C"],
        dict(h_a=h_a, h_c=h_c, a=a, b=b, g=g, d=d, t=t, k=k, r=r, K=K),
        [Flow(None, "S", "r*(S+I)"), Flow("S", None, "r*(S+I)*(S+I)/K"),
         Flow("S", "I", "h_a*A*S", infection=True), Flow("S", "I", "h_c*C*S", infection=True),
         Flow("S", None, "d*S"), Flow("I", "S", "t*I"), Flow("I", None, "(g+d)*I"),
         Flow(None, "C", "(g+d)*I", infection=nf), Flow("C", None, "d*(S+I)*C"), Flow("C", None, "k*C"),
         Flow(None, "A", "b*C", infection=nf), Flow("A", None, "a*A")],
        ["I", "A", "C"], dict(S=K * (1 - d / r), I=0.1, A=0.0, C=0.0), t_end=300)


def erlang_seir(stages=5, beta=0.6, sigma=0.2, gamma=0.2, mu=0.01, infectious_stages=1):
    """SEIR with gamma-distributed (Erlang) latent and infectious periods, Wearing, Rohani & Keeling, PLoS Medicine 2(7):e174 (2005): the exposed class has
    m = stages subclasses (progression rate m*sigma each, mean latent period 1/sigma) and the infectious class has n = infectious_stages subclasses (rate
    n*gamma each, mean infectious period 1/gamma); n = 1 gives the exponentially distributed infectious period (compartment I), n > 1 gives I1..In.
    Infection beta*S*(sum of the infectious subclasses) with N = 1; births equal deaths (Lambda = mu); mu = 0 is the paper's setting without demography.
    Analytic R0 = beta*(m*sigma/(m*sigma+mu))**m * (1 - q**n)/mu with q = n*gamma/(n*gamma+mu) (for mu = 0: beta/gamma)."""
    E = [f"E{i+1}" for i in range(stages)]
    I = ["I"] if infectious_stages == 1 else [f"I{i+1}" for i in range(infectious_stages)]
    fl = [Flow(None, "S", "mu")] + [Flow("S", E[0], "beta*S*(" + "+".join(I) + ")", infection=True)]
    for i in range(stages):
        nxt = E[i + 1] if i + 1 < stages else I[0]
        fl.append(Flow(E[i], nxt, f"{stages}*sigma*{E[i]}"))
    for j in range(infectious_stages):
        fl.append(Flow(I[j], I[j + 1] if j + 1 < infectious_stages else "R", f"{infectious_stages}*gamma*{I[j]}"))
    fl += [Flow(c, None, f"mu*{c}") for c in ["S"] + E + I + ["R"]]
    nm = f"SEIR with {stages} latent stages" + ("" if infectious_stages == 1 else f" and {infectious_stages} infectious stages")
    return Model(nm, ["S"] + E + I + ["R"], dict(beta=beta, sigma=sigma, gamma=gamma, mu=mu),
        fl, E + I, dict(S=0.99, **{e: 0.0 for e in E}, **{c: (0.01 if c == I[0] else 0.0) for c in I}, R=0.0), t_end=600)


TEMPLATES.update(sirs_diff_mortality=sirs_diff_mortality, cholera_two_pathways=cholera_two_pathways,
                 anthrax=anthrax, erlang_seir=erlang_seir)


def sirs_saturated_incidence(b=2.0, mu=0.1, beta=0.05, a=0.5, c=0.1, alpha=0.3, gamma=0.2):
    """SIRS with saturated incidence beta*S*I/(1+a*I) and disease-induced death (Vilnius Nonlinear Analysis paper,
    system (1)): dS = b - mu S - beta S I/(1+aI) + gamma R,  dI = beta S I/(1+aI) - (mu+c+alpha) I,  dR = alpha I - (mu+gamma) R."""
    return Model("SIRS with saturated incidence", ["S", "I", "R"],
        dict(b=b, mu=mu, beta=beta, a=a, c=c, alpha=alpha, gamma=gamma),
        [Flow(None, "S", "b"), Flow("S", "I", "beta*S*I/(1+a*I)", infection=True), Flow("I", "R", "alpha*I"),
         Flow("R", "S", "gamma*R"), Flow("S", None, "mu*S"), Flow("I", None, "(mu+c)*I"), Flow("R", None, "mu*R")],
        ["I"], dict(S=b / mu - 1.0, I=1.0, R=0.0), t_end=400)


def ross_macdonald(a=0.3, b=0.3, c=0.3, m=5.0, r=0.05, mu=0.1):
    """Ross-Macdonald host-vector model (Iiyambo 2017, system (1)), x = infected hosts, y = infected vectors (proportions):
    dx = a b m y (1-x) - r x,  dy = a c x (1-y) - mu y.  Written with susceptible classes Sh = 1-x, Sv = 1-y."""
    return Model("Ross-Macdonald host-vector model", ["Sh", "Ih", "Sv", "Iv"], dict(a=a, b=b, c=c, m=m, r=r, mu=mu),
        [Flow("Sh", "Ih", "a*b*m*Iv*Sh", infection=True), Flow("Ih", "Sh", "r*Ih"),
         Flow("Sv", "Iv", "a*c*Ih*Sv", infection=True), Flow("Iv", "Sv", "mu*Iv")],
        ["Ih", "Iv"], dict(Sh=0.99, Ih=0.01, Sv=0.99, Iv=0.01), t_end=400)


def sirs_nonlinear_hopf(b=1.0, delta=0.5, kappa=1.0, alpha=0.1, gamma=15.0, nu=0.1):
    """SIRS with nonlinear saturated incidence kappa*I^2*S/(1+alpha*I^2) (Tang, Huang, Ruan & Zhang, SIAM J. Appl. Math.
    69 (2008), model (1.2)). Two endemic equilibria, saddle-node, Hopf and Bogdanov-Takens bifurcations."""
    return Model("SIRS with nonlinear incidence (Hopf)", ["S", "I", "R"],
        dict(b=b, delta=delta, kappa=kappa, alpha=alpha, gamma=gamma, nu=nu),
        [Flow(None, "S", "b"), Flow("S", "I", "kappa*I**2*S/(1+alpha*I**2)", infection=True), Flow("I", "R", "gamma*I"),
         Flow("R", "S", "nu*R"), Flow("S", None, "delta*S"), Flow("I", None, "delta*I"), Flow("R", None, "delta*R")],
        ["I"], dict(S=b / delta - 1.0, I=1.0, R=0.0), t_end=400)


TEMPLATES.update(sirs_saturated_incidence=sirs_saturated_incidence, ross_macdonald=ross_macdonald,
                 sirs_nonlinear_hopf=sirs_nonlinear_hopf)


# ---------------------------------------------------------------------------------------------------- malaria (human-mosquito) models
def malaria_sirs_tilahun(Lambda_h=5.0, Lambda_v=500.0, alpha_h=0.01, alpha_v=0.1, beta_h=0.03, beta_v=0.02,
                         gamma_h=0.02, rho_h=0.001, omega_h=0.01):
    """SIRS humans, SI mosquitoes. Tilahun, "Backward bifurcation in SIRS malaria model", arXiv:1707.00924: standard incidence
    beta_h S_h I_v / N_h and beta_v S_v I_h / N_h, recruitment Lambda, loss of immunity omega_h, disease-induced death rho_h.
    The parameter VALUES are illustrative (the paper's own values were not available when this was written)."""
    Nh = "(Sh+Ih+Rh)"
    return Model("Malaria SIRS-SI (Tilahun)", ["Sh", "Ih", "Rh", "Sv", "Iv"],
        dict(Lambda_h=Lambda_h, Lambda_v=Lambda_v, alpha_h=alpha_h, alpha_v=alpha_v, beta_h=beta_h, beta_v=beta_v,
             gamma_h=gamma_h, rho_h=rho_h, omega_h=omega_h),
        [Flow(None, "Sh", "Lambda_h"), Flow(None, "Sv", "Lambda_v"),
         Flow("Sh", "Ih", f"beta_h*Sh*Iv/{Nh}", infection=True), Flow("Sv", "Iv", f"beta_v*Sv*Ih/{Nh}", infection=True),
         Flow("Ih", "Rh", "gamma_h*Ih"), Flow("Rh", "Sh", "omega_h*Rh"),
         Flow("Sh", None, "alpha_h*Sh"), Flow("Ih", None, "(alpha_h+rho_h)*Ih"), Flow("Rh", None, "alpha_h*Rh"),
         Flow("Sv", None, "alpha_v*Sv"), Flow("Iv", None, "alpha_v*Iv")],
        ["Ih", "Iv"], dict(Sh=480.0, Ih=20.0, Rh=0.0, Sv=4900.0, Iv=100.0), t_end=3000)


def malaria_partial_immunity(Lambda_h=3.0, Lambda_v=4.0, mu_h=0.00004, mu_v=0.015, gamma_h=0.0005, delta_h=0.0011,
                             b=0.4, beta_h=0.2, beta_v=0.2, sigma=0.5):
    """Malaria with partial immunity to reinfection, STANDARD incidence. "Mathematical Analysis of a Malaria Model with Partial
    Immunity to Reinfection", Abstract and Applied Analysis 2013, Article ID 405258, system (1). Recovered people can be reinfected
    with relative susceptibility sigma (0 = fully protected, 1 = not protected). Backward bifurcation is possible when sigma is large
    enough. Values are those the paper gives for its Figure 1 (it does not state beta_h or sigma there; those two are chosen here)."""
    Nh = "(Sh+Ih+Rh)"
    return Model("Malaria partial immunity (standard incidence)", ["Sh", "Ih", "Rh", "Sv", "Iv"],
        dict(Lambda_h=Lambda_h, Lambda_v=Lambda_v, mu_h=mu_h, mu_v=mu_v, gamma_h=gamma_h, delta_h=delta_h, b=b, beta_h=beta_h,
             beta_v=beta_v, sigma=sigma),
        [Flow(None, "Sh", "Lambda_h"), Flow(None, "Sv", "Lambda_v"),
         Flow("Sh", "Ih", f"b*beta_h*Sh*Iv/{Nh}", infection=True), Flow("Rh", "Ih", f"sigma*b*beta_h*Rh*Iv/{Nh}", infection=True),
         Flow("Sv", "Iv", f"b*beta_v*Sv*Ih/{Nh}", infection=True), Flow("Ih", "Rh", "gamma_h*Ih"),
         Flow("Sh", None, "mu_h*Sh"), Flow("Ih", None, "(mu_h+delta_h)*Ih"), Flow("Rh", None, "mu_h*Rh"),
         Flow("Sv", None, "mu_v*Sv"), Flow("Iv", None, "mu_v*Iv")],
        ["Ih", "Iv"], dict(Sh=70000.0, Ih=500.0, Rh=0.0, Sv=250.0, Iv=5.0), t_end=20000)


def malaria_partial_immunity_mass_action(Lambda_h=25.0, Lambda_v=500.0, mu_h=0.03, mu_v=0.03, gamma_h=0.6, delta_h=0.0001,
                                         b=0.5, beta_h=0.005, beta_v=0.00001, sigma=0.8):
    """The same malaria model with MASS-ACTION incidence (no division by the human population), system (25) of the same paper.
    The paper proves the disease-free state is globally stable when R_mass <= 1 and that there is no backward bifurcation.
    Default values are the paper's Figure 6 (endemic case, R_mass = 9.18). The paper does not say which of its two transmission
    values is beta_h and which beta_v; R_mass does not depend on that."""
    return Model("Malaria partial immunity (mass action)", ["Sh", "Ih", "Rh", "Sv", "Iv"],
        dict(Lambda_h=Lambda_h, Lambda_v=Lambda_v, mu_h=mu_h, mu_v=mu_v, gamma_h=gamma_h, delta_h=delta_h, b=b, beta_h=beta_h,
             beta_v=beta_v, sigma=sigma),
        [Flow(None, "Sh", "Lambda_h"), Flow(None, "Sv", "Lambda_v"),
         Flow("Sh", "Ih", "b*beta_h*Sh*Iv", infection=True), Flow("Rh", "Ih", "sigma*b*beta_h*Rh*Iv", infection=True),
         Flow("Sv", "Iv", "b*beta_v*Sv*Ih", infection=True), Flow("Ih", "Rh", "gamma_h*Ih"),
         Flow("Sh", None, "mu_h*Sh"), Flow("Ih", None, "(mu_h+delta_h)*Ih"), Flow("Rh", None, "mu_h*Rh"),
         Flow("Sv", None, "mu_v*Sv"), Flow("Iv", None, "mu_v*Iv")],
        ["Ih", "Iv"], dict(Sh=800.0, Ih=30.0, Rh=0.0, Sv=16000.0, Iv=500.0), t_end=1500)


def malaria_chitnis(Lambda_h=3.285e-2, psi_h=7.666e-5, psi_v=0.4, sigma_vh=0.56, beta_hv=2.0e-2, beta_vh=0.8333,
                    beta_vh_r=8.333e-3, nu_h=8.333e-2, nu_v=0.1, gamma_h=3.704e-3, delta_h=3.45392e-4, rho_h=1.46e-2,
                    mu1_h=4.212e-5, mu2_h=1.0e-7, mu1_v=0.1429, mu2_v=2.279e-4):
    """Malaria SEIRS (humans) - SEI (mosquitoes) with logistic-type growth and human immigration, from N. Chitnis's thesis
    (Using Mathematical Models in Controlling the Spread of Malaria, Univ. of Arizona, 2005), equations (2.1) and Table 2.3
    (time in days); the model family of Chitnis, Cushing & Hyman, SIAM J. Appl. Math. 67 (2006) 24-45. Humans: S, E, I, R with
    recovered carriers still infectious to mosquitoes at the lower rate beta_vh_r. Death/emigration rates mu1 + mu2*N.
    With delta_h = 3.45392e-4 the bifurcation at R0 = 1 is reported as subcritical (backward); with delta_h = 3.41938e-5 supercritical."""
    Nh, Nv = "(Sh+Eh+Ih+Rh)", "(Sv+Ev+Iv)"
    fh, fv = f"(mu1_h+mu2_h*{Nh})", f"(mu1_v+mu2_v*{Nv})"
    lam_h, lam_v = f"sigma_vh*beta_hv*Iv/{Nh}", f"sigma_vh*(beta_vh*Ih+beta_vh_r*Rh)/{Nh}"
    return Model("Malaria SEIRS-SEI (Chitnis thesis 2005)", ["Sh", "Eh", "Ih", "Rh", "Sv", "Ev", "Iv"],
        dict(Lambda_h=Lambda_h, psi_h=psi_h, psi_v=psi_v, sigma_vh=sigma_vh, beta_hv=beta_hv, beta_vh=beta_vh, beta_vh_r=beta_vh_r,
             nu_h=nu_h, nu_v=nu_v, gamma_h=gamma_h, delta_h=delta_h, rho_h=rho_h, mu1_h=mu1_h, mu2_h=mu2_h, mu1_v=mu1_v, mu2_v=mu2_v),
        [Flow(None, "Sh", f"Lambda_h+psi_h*{Nh}"), Flow(None, "Sv", f"psi_v*{Nv}"),
         Flow("Rh", "Sh", "rho_h*Rh"),
         Flow("Sh", "Eh", f"{lam_h}*Sh", infection=True), Flow("Eh", "Ih", "nu_h*Eh"), Flow("Ih", "Rh", "gamma_h*Ih"),
         Flow("Sv", "Ev", f"{lam_v}*Sv", infection=True), Flow("Ev", "Iv", "nu_v*Ev"),
         Flow("Sh", None, f"{fh}*Sh"), Flow("Eh", None, f"{fh}*Eh"), Flow("Ih", None, f"({fh}+delta_h)*Ih"), Flow("Rh", None, f"{fh}*Rh"),
         Flow("Sv", None, f"{fv}*Sv"), Flow("Ev", None, f"{fv}*Ev"), Flow("Iv", None, f"{fv}*Iv")],
        ["Eh", "Ih", "Rh", "Ev", "Iv"], dict(Sh=300.0, Eh=10.0, Ih=30.0, Rh=0.0, Sv=1000.0, Ev=100.0, Iv=50.0), t_end=20000)


def malaria_chitnis_2006(Lambda_h=3.285e-2, psi_h=7.666e-5, psi_v=0.4, sigma_v=0.6, sigma_h=18.0, beta_hv=2.0e-2, beta_vh=0.8333,
                         beta_vh_r=8.333e-2, nu_h=8.333e-2, nu_v=0.1, gamma_h=3.704e-3, delta_h=3.454e-4, rho_h=1.46e-2,
                         mu1_h=4.212e-5, mu2_h=1.0e-7, mu1_v=0.1429, mu2_v=2.279e-4):
    """Malaria, humans S, E, I, R and mosquitoes S, E, I (Chitnis, Cushing & Hyman, SIAM J. Appl. Math. 67(1) (2006) 24-45, system (2.1)
    with infection rates (2.3) and total bites b = sigma_v*sigma_h*Nv*Nh/(sigma_v*Nv + sigma_h*Nh) of (2.4)). Humans: immigration Lambda_h,
    births psi_h*Nh, deaths and emigration mu1_h + mu2_h*Nh, disease death delta_h, recovered carriers (Rh) still infect mosquitoes at the lower
    probability beta_vh_r (the paper's beta-tilde). Mosquitoes: births psi_v*Nv, deaths mu1_v + mu2_v*Nv. Time unit: day. Defaults are the
    paper's Table 4.1 (R0 = 0.9898, where a stable endemic state exists below 1) and the initial state of its Fig. 4.2, initial condition 1."""
    Nh, Nv = "(Sh+Eh+Ih+Rh)", "(Sv+Ev+Iv)"
    fh, fv = f"(mu1_h+mu2_h*{Nh})", f"(mu1_v+mu2_v*{Nv})"
    den = f"(sigma_v*{Nv}+sigma_h*{Nh})"
    lam_h = f"sigma_v*sigma_h*beta_hv*Iv/{den}"                       # b_h * beta_hv * Iv/Nv with b_h = b/Nh
    lam_v = f"sigma_v*sigma_h*(beta_vh*Ih+beta_vh_r*Rh)/{den}"        # b_v * (beta_vh Ih + beta_vh_r Rh)/Nh with b_v = b/Nv
    return Model("Malaria SEIRS-SEI (Chitnis, Cushing & Hyman 2006)", ["Sh", "Eh", "Ih", "Rh", "Sv", "Ev", "Iv"],
        dict(Lambda_h=Lambda_h, psi_h=psi_h, psi_v=psi_v, sigma_v=sigma_v, sigma_h=sigma_h, beta_hv=beta_hv, beta_vh=beta_vh, beta_vh_r=beta_vh_r,
             nu_h=nu_h, nu_v=nu_v, gamma_h=gamma_h, delta_h=delta_h, rho_h=rho_h, mu1_h=mu1_h, mu2_h=mu2_h, mu1_v=mu1_v, mu2_v=mu2_v),
        [Flow(None, "Sh", f"Lambda_h+psi_h*{Nh}"), Flow(None, "Sv", f"psi_v*{Nv}"),
         Flow("Rh", "Sh", "rho_h*Rh"),
         Flow("Sh", "Eh", f"{lam_h}*Sh", infection=True), Flow("Eh", "Ih", "nu_h*Eh"), Flow("Ih", "Rh", "gamma_h*Ih"),
         Flow("Sv", "Ev", f"{lam_v}*Sv", infection=True), Flow("Ev", "Iv", "nu_v*Ev"),
         Flow("Sh", None, f"{fh}*Sh"), Flow("Eh", None, f"{fh}*Eh"), Flow("Ih", None, f"({fh}+delta_h)*Ih"), Flow("Rh", None, f"{fh}*Rh"),
         Flow("Sv", None, f"{fv}*Sv"), Flow("Ev", None, f"{fv}*Ev"), Flow("Iv", None, f"{fv}*Iv")],
        ["Eh", "Ih", "Rh", "Ev", "Iv"], dict(Sh=400.0, Eh=10.0, Ih=30.0, Rh=0.0, Sv=1000.0, Ev=100.0, Iv=50.0), t_end=2000)


TEMPLATES.update(malaria_sirs_tilahun=malaria_sirs_tilahun, malaria_partial_immunity=malaria_partial_immunity,
                 malaria_partial_immunity_mass_action=malaria_partial_immunity_mass_action, malaria_chitnis=malaria_chitnis,
                 malaria_chitnis_2006=malaria_chitnis_2006)


def dengue_esteva_vargas(mu_h=4.57e-5, mu_v=0.25, A=5000.0, b=0.5, beta_hv=0.75, beta_vh=1.0, gamma_h=0.1428, N_h=10000.0, m=0.0):
    """Dengue, host-vector, constant human population and variable vector population (Esteva & Vargas, Mathematical Biosciences
    150 (1998) 131-151, system (1)). Humans S, I, R (lifelong immunity, births = deaths = mu_h N_h); mosquitoes S, I with constant
    recruitment A (so the vector total tends to A/mu_v); no aquatic stage. A bite lands on a human with probability N_h/(N_h + m), where m is
    the number of alternative hosts (m = 0: all bites on humans, as in every figure of the paper). beta_hv: vector to human (the paper's
    beta_H), beta_vh: human to vector (the paper's beta_V). Time unit: day. Defaults are the paper's Fig. 1(c), (d): R0 of the paper's
    threshold = 10.5 (square root 3.24); with A = 400 (Fig. 1(a), (b)) the threshold is 0.84. One infected human introduced. The default horizon is
    2000 days: the paper's figure runs 15,000 days, where the infection dies down to far less than one individual and returns after about
    3,300 days; solvers then disagree about the timing of the return, so the simulation checks fail beyond about 3,500 days."""
    return Model("Dengue host-vector (Esteva-Vargas)", ["Sh", "Ih", "Rh", "Sv", "Iv"],
        dict(mu_h=mu_h, mu_v=mu_v, A=A, b=b, beta_hv=beta_hv, beta_vh=beta_vh, gamma_h=gamma_h, N_h=N_h, m=m),
        [Flow(None, "Sh", "mu_h*N_h"), Flow(None, "Sv", "A"),
         Flow("Sh", "Ih", "b*beta_hv*Sh*Iv/(N_h+m)", infection=True), Flow("Sv", "Iv", "b*beta_vh*Sv*Ih/(N_h+m)", infection=True),
         Flow("Ih", "Rh", "gamma_h*Ih"),
         Flow("Sh", None, "mu_h*Sh"), Flow("Ih", None, "mu_h*Ih"), Flow("Rh", None, "mu_h*Rh"),
         Flow("Sv", None, "mu_v*Sv"), Flow("Iv", None, "mu_v*Iv")],
        ["Ih", "Iv"], dict(Sh=N_h - 1.0, Ih=1.0, Rh=0.0, Sv=A / mu_v, Iv=0.0), t_end=2000)

TEMPLATES.update(dengue_esteva_vargas=dengue_esteva_vargas)


def cholera_codeco(H=10000.0, n=0.0001, a=1.0, K=1.0e6, r=0.2, nb=0.1, mb=0.43, e=10.0):
    """Cholera with an aquatic reservoir (Codeco, BMC Infectious Diseases 1 (2001) 1). Humans: constant population H, susceptibles S and
    infected I (recovered people are not tracked: R = H - S - I); toxigenic V. cholerae in the water B (cells/ml). Infection rate
    a*S*B/(K+B) (a logistic dose-response, K = concentration giving a 50% chance of infection), susceptibles replenished at n(H - S),
    recovery r, bacteria grow at nb, die at mb, and each infected person adds e to B. The paper's equations did not survive text extraction;
    they are reconstructed from its description and reproduce the printed critical susceptible numbers of its Table 2 exactly
    (13,200 and 6,600). The paper gives only nb - mb = -0.33 for its example communities; nb = 0.1, mb = 0.43 is a chosen split. Time unit: day.
    Defaults are the paper's community 2 (epidemic); community 1 (cholera-free) has a = 0.5; community 3 (endemic) has n = 0.001."""
    return Model("Cholera with an aquatic reservoir (Codeco)", ["S", "I", "B"], dict(H=H, n=n, a=a, K=K, r=r, nb=nb, mb=mb, e=e),
        [Flow(None, "S", "n*H"), Flow("S", None, "n*S"), Flow("S", "I", "a*S*B/(K+B)", infection=True), Flow("I", None, "r*I"),
         Flow(None, "B", "nb*B"), Flow("B", None, "mb*B"), Flow(None, "B", "e*I")],
        ["I", "B"], dict(S=H - 1.0, I=1.0, B=0.0), t_end=730)

TEMPLATES.update(cholera_codeco=cholera_codeco)


def hiv_anderson(B=1333.3, mu=1/32, beta=0.119, c=10.0, v=0.2, p=0.3, d=1.0, N0=100000.0):
    """HIV transmission and progression to AIDS, the homogeneous-mixing model with recruitment of Anderson, Medley, May & Johnson (IMA J. Math.
    Appl. Med. Biol. 3 (1986) 229-263), Section 4.2, equations (4.9a-d). Susceptibles S; infected and infectious I; AIDS cases A (no longer
    transmit); HIV-positive without AIDS P (do not transmit). The paper calls these X, Y, A and Z.
    Recruitment B, natural death mu, force of infection beta*c*I/N (beta: probability of transmission per partnership, c: new partners per
    year), infected leave I at rate v: a fraction p to AIDS, 1 - p to P; extra AIDS death rate d. N = S + I + P + A. Time unit: year.
    Defaults are the values of the paper's Fig. 10: D = 1/v = 5 years, p = 0.3, d = 1 per year, mu = 1/32 per year, N(0) = 100,000,
    recruitment 1333.3 per year (as printed; the population therefore falls toward B/mu = 42,667). beta*c = 1.19 gives R0 = beta*c/(mu + v)
    = 5.15, the paper's R0 (the paper defines R0 = beta*c*D for the model without deaths; c = 10 is a chosen value, only beta*c matters).
    One index case; the paper's horizon is 28-30 years."""
    return Model("HIV transmission and AIDS (Anderson et al.)", ["S", "I", "A", "P"], dict(B=B, mu=mu, beta=beta, c=c, v=v, p=p, d=d),
        [Flow(None, "S", "B"), Flow("S", "I", "beta*c*S*I/N", infection=True), Flow("I", "A", "p*v*I"), Flow("I", "P", "(1-p)*v*I"),
         Flow("S", None, "mu*S"), Flow("I", None, "mu*I"), Flow("A", None, "(d+mu)*A"), Flow("P", None, "mu*P")],
        ["I", "A", "P"], dict(S=N0 - 1.0, I=1.0, A=0.0, P=0.0), t_end=30)

TEMPLATES.update(hiv_anderson=hiv_anderson)


def _siq(kind, incidence, A, d, beta, gamma, delta, epsilon, alpha1, alpha2):
    """Common builder for the six quarantine models of Hethcote, Zhien & Shengbing (2002), Math. Biosci. 180:141-160.
    kind 'S' (SIQS, no immunity: I and Q return to S) or 'R' (SIQR, permanent immunity: I and Q go to R)."""
    comps = ["S", "I", "Q"] + (["R"] if kind == "R" else [])
    P = dict(A=A, d=d, beta=beta, gamma=gamma, delta=delta, epsilon=epsilon)
    if kind == "S":
        P["alpha"] = alpha1                                   # the paper's alpha (same in I and Q)
    else:
        P["alpha1"], P["alpha2"] = alpha1, alpha2
    a1, a2 = ("alpha", "alpha") if kind == "S" else ("alpha1", "alpha2")
    den = dict(mass="", standard="/N", adjusted="/(S+I)" if kind == "S" else "/(S+I+R)")[incidence]
    to = "S" if kind == "S" else "R"
    flows = [Flow(None, "S", "A"), Flow("S", "I", "beta*S*I" + den, infection=True), Flow("I", to, "gamma*I"), Flow("I", "Q", "delta*I"),
             Flow("Q", to, "epsilon*Q"), Flow("S", None, "d*S"), Flow("I", None, "(d+%s)*I" % a1), Flow("Q", None, "(d+%s)*Q" % a2)]
    if kind == "R":
        flows.append(Flow("R", None, "d*R"))
    init = dict(S=0.999, I=0.001, Q=0.0, **({"R": 0.0} if kind == "R" else {}))
    return comps, P, flows, init


_SIQ_NAMES = dict(mass="simple mass action incidence", standard="standard incidence", adjusted="quarantine-adjusted incidence")


def _siq_model(kind, incidence, t_end, **kw):
    comps, P, flows, init = _siq(kind, incidence, **kw)
    if (kind, incidence) == ("R", "adjusted"):
        # Starting from one small outbreak the first epidemic leaves the infected far below one individual, and the integrators then disagree
        # about the timing of the return; the model is started close to its endemic state instead (the Section 8 example, I* = 0.000688)
        init = dict(S=0.4985, I=0.0010, Q=0.0031, R=0.4974)
    return Model("SIQ%s with %s (Hethcote et al.)" % (kind, _SIQ_NAMES[incidence]), comps, P, flows, ["I", "Q"], init, t_end=t_end)


_SIQ_DEFAULTS = dict(A=0.00027473, d=0.00027473, beta=0.40054946, gamma=0.1, delta=0.1, epsilon=0.022, alpha1=0.0, alpha2=0.0)


def _siq_fn(kind, incidence, t_end, doc):
    if kind == "S":
        def f(A=0.00027473, d=0.00027473, beta=0.40054946, gamma=0.1, delta=0.1, epsilon=0.022, alpha=0.0):
            return _siq_model(kind, incidence, t_end, A=A, d=d, beta=beta, gamma=gamma, delta=delta, epsilon=epsilon, alpha1=alpha, alpha2=alpha)
    else:
        def f(A=0.00027473, d=0.00027473, beta=0.40054946, gamma=0.1, delta=0.1, epsilon=0.022, alpha1=0.0, alpha2=0.0):
            return _siq_model(kind, incidence, t_end, A=A, d=d, beta=beta, gamma=gamma, delta=delta, epsilon=epsilon, alpha1=alpha1, alpha2=alpha2)
    f.__name__ = "siq%s_%s" % (kind.lower(), "mass_action" if incidence == "mass" else incidence)
    f.__doc__ = doc
    return f


_SIQ_DOC = ("Hethcote, Zhien & Shengbing (2002), Effects of quarantine in six endemic models for infectious diseases, Math. Biosci. 180:141-160, "
            "Section %s, system (%s). Susceptible S, infectious not quarantined I, quarantined Q%s. Recruitment A, natural death d, contact rate beta, "
            "rate gamma at which I %s, rate delta at which I goes to quarantine, rate epsilon at which Q %s, extra disease death rates %s. "
            "Quarantined people do not infect. Time unit: week (the paper's unit); defaults are proportions (A/d = 1) with the Section 8 values "
            "d = A = 0.00027473 per week (70 years), gamma = delta = 0.1, epsilon = 0.022, no disease deaths, beta = Rq*(gamma+d+delta) with Rq = 2. "
            "The incidence is %s.")
_SIQ_WHERE = dict(
    siqs_mass_action=("S", "2", "1", "SIQS", "mass"), siqs_standard=("S", "3", "2", "SIQS", "standard"), siqs_adjusted=("S", "4", "5", "SIQS", "adjusted"),
    siqr_mass_action=("R", "5", "6", "SIQR", "mass"), siqr_standard=("R", "6", "7", "SIQR", "standard"), siqr_adjusted=("R", "7", "11", "SIQR", "adjusted"))
_SIQ_T = dict(siqs_mass_action=2000, siqs_standard=2000, siqs_adjusted=2000, siqr_mass_action=2000, siqr_standard=2000, siqr_adjusted=3000)
for _k, (_kind, _sec, _eq, _lab, _inc) in _SIQ_WHERE.items():
    _f = _siq_fn(_kind, _inc, _SIQ_T[_k],
                 _SIQ_DOC % (_sec, _eq, "" if _kind == "S" else ", removed (immune) R",
                             "returns to S" if _kind == "S" else "recovers (to R)", "returns to S" if _kind == "S" else "moves to R",
                             "alpha in I and Q" if _kind == "S" else "alpha1 (I) and alpha2 (Q)",
                             {"mass": "beta*S*I", "standard": "beta*S*I/N", "adjusted": "beta*S*I/(N - Q)"}[_inc]))
    globals()[_k] = _f
    TEMPLATES[_k] = _f


def sidarthe(alpha=0.570, beta=0.011, gamma=0.456, delta=0.011, epsilon=0.171, theta=0.371, zeta=0.125, eta=0.125, mu=0.017, nu=0.027,
             tau=0.01, lam=0.034, rho=0.034, kappa=0.017, xi=0.017, sigma=0.017):
    """SIDARTHE, COVID-19 in Italy (Giordano, Blanchini, Bruno, Colaneri, Di Filippo, Di Matteo & Colaneri, Nature Medicine 26 (2020) 855-860).
    Eight states, as fractions of the population: S susceptible, I infected undetected without or with few symptoms, D diagnosed without
    symptoms, A ailing (undetected, symptomatic), R recognised (diagnosed, symptomatic), T threatened (diagnosed, life-threatening), H healed,
    E extinct (dead). Closed population: no births or other deaths. alpha, beta, gamma, delta: transmission from contact with I, D, A, R;
    epsilon, theta: detection of asymptomatic and symptomatic cases; zeta, eta: onset of symptoms in undetected and detected cases;
    mu, nu: onset of life-threatening symptoms in undetected and detected cases; tau: mortality of T; lam (lambda in the paper), rho, kappa,
    xi, sigma: recovery from I, D, A, R, T. Time unit: day. Defaults are the paper's day-1 values (R0 = 2.38 for Italy, before any
    countermeasure; 350 days is the paper's projection horizon); the paper changes them in stages (day 4, 12, 22, 28, 38) as measures took effect. Initial state of the paper: 200, 20,
    1 and 2 people per 60 million in I, D, A, R."""
    return Model("SIDARTHE COVID-19 (Giordano et al.)", ["S", "I", "D", "A", "R", "T", "H", "E"],
        dict(alpha=alpha, beta=beta, gamma=gamma, delta=delta, epsilon=epsilon, theta=theta, zeta=zeta, eta=eta, mu=mu, nu=nu, tau=tau,
             lam=lam, rho=rho, kappa=kappa, xi=xi, sigma=sigma),
        [Flow("S", "I", "S*(alpha*I + beta*D + gamma*A + delta*R)", infection=True),
         Flow("I", "D", "epsilon*I"), Flow("I", "A", "zeta*I"), Flow("I", "H", "lam*I"),
         Flow("D", "R", "eta*D"), Flow("D", "H", "rho*D"),
         Flow("A", "R", "theta*A"), Flow("A", "T", "mu*A"), Flow("A", "H", "kappa*A"),
         Flow("R", "T", "nu*R"), Flow("R", "H", "xi*R"),
         Flow("T", "H", "sigma*T"), Flow("T", "E", "tau*T")],
        ["I", "D", "A", "R", "T"],
        dict(S=1.0 - 223.0 / 60e6, I=200.0 / 60e6, D=20.0 / 60e6, A=1.0 / 60e6, R=2.0 / 60e6, T=0.0, H=0.0, E=0.0), t_end=350)

TEMPLATES.update(sidarthe=sidarthe)


def ebola_legrand(a=1 / 7, c_h=1 / 5, c_d=1 / 9.6, c_i=1 / 10, c_f=1 / 2, c_dh=1 / 4.6, c_ih=1 / 5, h1=0.67, d1=0.80, d2=0.80,
                  bI=0.588 / 7, bH=0.794 / 7, bF=7.653 / 7, N0=200000.0):
    """Ebola haemorrhagic fever with three settings of transmission: community, hospital and burial. Deterministic version of the stochastic
    model of Legrand, Grais, Boelle, Valleron & Flahault (Epidemiology and Infection 135 (2007) 610-621; Table 2 transition rates, Table 3 values for
    the Democratic Republic of Congo 1995). Compartments: S, E exposed, I infectious in the community, H hospitalised (infectious), F dead and not yet
    buried (infectious), R removed (recovered, or buried). a: 1 / incubation period; c_h: 1 / time from onset to hospitalisation; c_d and c_i: 1 / time
    from onset to death or to recovery for cases never hospitalised; c_dh and c_ih: 1 / time from hospitalisation to death or to recovery (the paper
    derives them: 1/(1/c_d - 1/c_h) = 1/4.6 and 1/(1/c_i - 1/c_h) = 1/5 days, kept as separate inputs here); c_f: 1 / time from death to burial;
    h1: probability that a community case is hospitalised; d1, d2: probability of death among non-hospitalised and hospitalised cases;
    bI, bH, bF: transmission coefficients in the community, hospital and at burials. Time unit: day (the paper gives the coefficients per week;
    they are divided by 7 here). The paper's simulations are stochastic; this is the deterministic mean-field system of the same transitions.
    Control measures (the paper cuts hospital and burial transmission to 0 and community transmission by a factor 1 - z from an intervention
    date) are not part of the template: set bH = bF = 0 and scale bI to see the post-intervention reproduction number. N0 = 200,000; 3 index cases."""
    return Model("Ebola: community, hospital and burial (Legrand et al.)", ["S", "E", "I", "H", "F", "R"],
        dict(a=a, c_h=c_h, c_d=c_d, c_i=c_i, c_f=c_f, c_dh=c_dh, c_ih=c_ih, h1=h1, d1=d1, d2=d2, bI=bI, bH=bH, bF=bF),
        [Flow("S", "E", "S*(bI*I + bH*H + bF*F)/N", infection=True), Flow("E", "I", "a*E"),
         Flow("I", "H", "c_h*h1*I"), Flow("I", "F", "c_d*d1*(1-h1)*I"), Flow("I", "R", "c_i*(1-h1)*(1-d1)*I"),
         Flow("H", "F", "c_dh*d2*H"), Flow("H", "R", "c_ih*(1-d2)*H"), Flow("F", "R", "c_f*F")],
        ["E", "I", "H", "F"], dict(S=N0 - 3.0, E=0.0, I=3.0, H=0.0, F=0.0, R=0.0), t_end=300)

TEMPLATES.update(ebola_legrand=ebola_legrand)


def silal_slbi_treatment(beta=10 * 7 / 365.25, r1=1.0, r2=1.0, rt=2.0, rq=1.0, rd=1 / 12, p=0.1, N0=1000.0):
    """SLBI model with drug therapy, Model 3 of Silal, Little, Barnes & White, Health Systems 5(3):178-191 (2016), Appendix A. S susceptible,
    L latent, B symptomatic but not yet infectious, I infectious. A proportion p of symptomatic and infectious people is treated: treated people
    return to S at the single rate 1/(q+tau) (no treated compartment), untreated people recover naturally. Force of infection beta I / N.
    Rates are per week: r1 = 1/sigma1 (latency 1 week), r2 = 1/sigma2 (time to infectiousness 1 week), rt = 1/tau (time to seek treatment
    0.5 week), rq = 1/q (drug recovery 1 week), rd = 1/delta (natural recovery 12 weeks); 1/(q+tau) is written rq*rt/(rq+rt). beta is the paper's
    10 per annum converted to per week. No births or deaths; N0 = 1000 people, one initial latent case. Models 2 and 4 of the paper use a fixed
    time delay and cannot be written as ordinary differential equations."""
    QT = "(rq*rt/(rq+rt))"
    return Model("SLBI with drug therapy (Silal et al. 2016, Model 3)", ["S", "L", "B", "I"],
        dict(beta=beta, r1=r1, r2=r2, rt=rt, rq=rq, rd=rd, p=p),
        [Flow("S", "L", "beta*I/N*S", infection=True), Flow("L", "B", "r1*L"), Flow("B", "I", "(1-p)*r2*B"), Flow("B", "S", f"p*{QT}*B"),
         Flow("I", "S", f"((1-p)*rd+p*{QT})*I")],
        ["L", "B", "I"], dict(S=N0 - 1.0, L=1.0, B=0.0, I=0.0), t_end=1000, sweep="beta", time_unit="week")


def silal_slbi_alternate(beta=10 * 7 / 365.25, r1=1.0, r2=1.0, rt=2.0, rq=1.0, rd=1 / 12, p=0.1, N0=1000.0):
    """Alternate stratified SLBI model with drug therapy, Model 6 of Silal, Little, Barnes & White, Health Systems 5(3):178-191 (2016), Appendix A.
    The probability of treatment p is applied once, at infection: a fraction p of new infections is destined to be treated (LT, BT, IT) and the rest
    is never treated (LU, BU, IU). Treated people recover at 1/(q+tau); untreated people recover naturally at 1/delta. Force of infection
    beta (IU + IT) / N. Same parameters, units and start as the SLBI template (Model 3); at p = 0 the two models coincide. Models 2 and 4 of the
    paper use a fixed time delay and cannot be written as ordinary differential equations."""
    QT = "(rq*rt/(rq+rt))"
    lam = "beta*(IU+IT)/N"
    return Model("Alternate stratified SLBI with drug therapy (Silal et al. 2016, Model 6)",
        ["S", "LU", "LT", "BU", "IU", "BT", "IT"], dict(beta=beta, r1=r1, r2=r2, rt=rt, rq=rq, rd=rd, p=p),
        [Flow("S", "LU", f"(1-p)*{lam}*S", infection=True), Flow("S", "LT", f"p*{lam}*S", infection=True),
         Flow("LU", "BU", "r1*LU"), Flow("LT", "BT", "r1*LT"), Flow("BU", "IU", "r2*BU"), Flow("IU", "S", "rd*IU"),
         Flow("BT", "IT", "r2*BT"), Flow("BT", "S", f"{QT}*BT"), Flow("IT", "S", f"{QT}*IT")],
        ["LU", "LT", "BU", "IU", "BT", "IT"], dict(S=N0 - 1.0, LU=1.0, LT=0.0, BU=0.0, IU=0.0, BT=0.0, IT=0.0), t_end=1000, sweep="beta",
        time_unit="week")


TEMPLATES.update(silal_slbi_treatment=silal_slbi_treatment, silal_slbi_alternate=silal_slbi_alternate)


# ---------------------------------------------------------------------------------------------------- units and plain-language names
# The built-in models are illustrative, so their TIME unit is left undeclared (units are written with the generic word 'time'). Set
# "time_unit" in the model file to give the rates a real unit. Population units are declared where the model's own numbers fix them.
# Names describe the role each parameter plays in the rate expressions; they are not citations (no source is claimed).

def sepia_gatto(betaP=3.7857083, betaI=0.1286, betaA=0.1249, deltaE=0.3012048, deltaP=1.3333333, eta=0.2469136, gammaI=0.0698324, alphaI=0.0412712,
                gammaA=0.1396648, gammaH=0.0698324, alphaH=0.0412712, gammaQ=0.0698324, sigma=0.25, zeta=0.4, N0=6.0e7):
    """SEPIA, COVID-19 in Italy, one well-mixed community (adaptation of Gatto, Bertuzzo, Mari, Miccoli, Carraro, Casagrandi & Rinaldo,
    PNAS 117(19):10484-10491, 2020, eq. [1] without the 107-province mobility network). S susceptible, E exposed, P presymptomatic infectious,
    I infectious with heavy symptoms, A asymptomatic or mildly symptomatic infectious, H hospitalised, Q quarantined at home, R recovered, D dead.
    Force of infection (betaP P + betaI I + betaA A)/(S+E+P+I+A+R). Time unit: day. Defaults: Table 2 medians (1/deltaE 3.32 d, 1/deltaP 0.75 d,
    1/eta 4.05 d, 1/gammaI 14.32 d, 1/alphaI 24.23 d, betaA/betaP 0.033, betaI/betaA 1.03) with the fixed values of the Methods (sigma 0.25, zeta 0.4,
    gammaQ = gammaI = gammaH, gammaA = 2 gammaI, alphaH = alphaI), and betaP chosen so that the next-generation R0 of this single community is
    3.60 (the paper's generalized R0). Change of the paper: the printed equation for R lacks the recovery flow gammaQ Q of the quarantined, which
    this template adds (the text says that people who recover populate R). Start: one exposed person in 60 million."""
    return Model("SEPIA COVID-19 (Gatto et al., one community)", ["S", "E", "P", "I", "A", "H", "Q", "R", "D"],
        dict(betaP=betaP, betaI=betaI, betaA=betaA, deltaE=deltaE, deltaP=deltaP, eta=eta, gammaI=gammaI, alphaI=alphaI, gammaA=gammaA,
             gammaH=gammaH, alphaH=alphaH, gammaQ=gammaQ, sigma=sigma, zeta=zeta),
        [Flow("S", "E", "S*(betaP*P+betaI*I+betaA*A)/(S+E+P+I+A+R)", infection=True),
         Flow("E", "P", "deltaE*E"), Flow("P", "I", "sigma*deltaP*P"), Flow("P", "A", "(1-sigma)*deltaP*P"),
         Flow("I", "H", "(1-zeta)*eta*I"), Flow("I", "Q", "zeta*eta*I"), Flow("I", "R", "gammaI*I"), Flow("I", "D", "alphaI*I"),
         Flow("A", "R", "gammaA*A"), Flow("H", "R", "gammaH*H"), Flow("H", "D", "alphaH*H"), Flow("Q", "R", "gammaQ*Q")],
        ["E", "P", "I", "A", "H", "Q"],
        dict(S=N0 - 1.0, E=1.0, P=0.0, I=0.0, A=0.0, H=0.0, Q=0.0, R=0.0, D=0.0), t_end=250)


TEMPLATES.update(sepia_gatto=sepia_gatto)


def cholera_tien_earn(betaI=0.1072, betaW=0.1072, gamma=0.0793, xi=0.0333, mu=0.0):
    """SIWR waterborne pathogen model, scaled system (2) of Tien & Earn, Bull. Math. Biol. 72 (2010) 1506-1533: s, i, r are proportions of the
    population (s + i + r = 1), w = xi W/(alpha N) the pathogen concentration in the water scaled so that it equals i at balance. betaI: person-to-person
    transmission; betaW: person-water-person transmission (it contains the shedding rate alpha and the water-contact rate); gamma: recovery; xi: decay
    rate of the pathogen in the water, independent of the death rate mu (the paper's key parameter); mu: birth and death rate (0 in the paper's Figs. 2 and 3,
    which show epidemics without demography). R0 = (betaI + betaW)/(gamma + mu). Defaults: Fig. 3 (betaI = betaW = 0.1072, gamma = 0.0793, xi = 0.0333 per day,
    mu = 0; R0 = 2.70, infectious period 12.6 days) with the paper's start s0 = 0.99, i0 = 0.01, w0 = 0 and its 258-day span. Give mu > 0 for the endemic state."""
    return Model("Waterborne pathogen SIWR (Tien & Earn)", ["S", "I", "R", "W"],
        dict(betaI=betaI, betaW=betaW, gamma=gamma, xi=xi, mu=mu),
        [Flow(None, "S", "mu"), Flow("S", "I", "betaW*S*W", infection=True), Flow("S", "I", "betaI*S*I", infection=True),
         Flow("I", "R", "gamma*I"), Flow(None, "W", "xi*I"), Flow("W", None, "xi*W"),
         Flow("S", None, "mu*S"), Flow("I", None, "mu*I"), Flow("R", None, "mu*R")],
        ["I", "W"], dict(S=0.99, I=0.01, R=0.0, W=0.0), t_end=258)


TEMPLATES.update(cholera_tien_earn=cholera_tien_earn)


def tb_feng_exogenous(beta=0.8, c=10.0, p=0.4, sigma=0.9, mu=0.0166667, k=0.005, d=0.1, r=2.0, Lambda=417.0):
    """TB with exogenous reinfection, Feng, Castillo-Chavez & Capurro, Theoretical Population Biology 57 (2000) 235-247, system (1.1): susceptible S, exposed
    (latent) E, infectious I, effectively treated T (still susceptible, to a reduced degree sigma). Lambda: recruitment; beta, c: infection probability per contact and
    contact rate (only beta*c matters); sigma*beta: infection rate of treated people (0 <= sigma <= 1); p: level of reinfection of the latently infected (p*beta*c*E*I/N);
    mu: natural death; k: progression from latent to infectious; d: death from the disease; r: treatment rate. R0 = (beta c/(mu+r+d)) (k/(mu+k)) does not depend on p.
    Time unit: year. Defaults: the values of Fig. 2 (mu = 1/60, d = 0.1, p = 0.4, sigma = 0.9, Lambda = 417, k = 0.005, r = 2; the paper prints mu = 0.016, which
    does not give its numbers, see the evidence record; beta*c = 8 reproduces them, the split into beta and c is a chosen one): R0 = 0.87, p0 = 0.30, three equilibria, bistable.
    Start: 6000 infectious (inside the basin of the endemic equilibrium; 3000 already dies out)."""
    N = "(S+E+I+T)"
    return Model("TB with exogenous reinfection (Feng et al.)", ["S", "E", "I", "T"],
        dict(beta=beta, c=c, p=p, sigma=sigma, mu=mu, k=k, d=d, r=r, Lambda=Lambda),
        [Flow(None, "S", "Lambda"), Flow("S", "E", f"beta*c*S*I/{N}", infection=True),
         Flow("T", "E", f"sigma*beta*c*T*I/{N}", infection=True), Flow("E", "I", f"p*beta*c*E*I/{N}", infection=True),
         Flow("E", "I", "k*E"), Flow("I", "T", "r*I"),
         Flow("S", None, "mu*S"), Flow("E", None, "mu*E"), Flow("I", None, "(mu+d)*I"), Flow("T", None, "mu*T")],
        ["E", "I"], dict(S=Lambda / mu - 6000.0, E=0.0, I=6000.0, T=0.0), t_end=600, sweep="beta")


TEMPLATES.update(tb_feng_exogenous=tb_feng_exogenous)

_RATE = "1/time"
_NONE = "dimensionless"


def _declared(fn, meta):
    pop, info = meta

    def make(*a, **k):
        m = fn(*a, **k)
        m.declare(pop_unit=pop, param_info={n: dict(unit=e[1], label=e[0], **(dict(min=e[2], max=e[3]) if len(e) == 4 else {}))
                                            for n, e in info.items() if n in m.parameters})
        return m
    make.__name__, make.__doc__ = fn.__name__, fn.__doc__
    return make


_META = dict(
    sir_demography=("proportion", dict(beta=("Transmission rate", _RATE), gamma=("Recovery rate", _RATE), mu=("Death rate", _RATE),
                                       Lambda=("Birth (recruitment) rate", _RATE))),
    seir_demography=("proportion", dict(beta=("Transmission rate", _RATE), sigma=("Rate of leaving the latent stage (1 / latent period)", _RATE),
                                        gamma=("Recovery rate", _RATE), mu=("Death rate", _RATE), Lambda=("Birth (recruitment) rate", _RATE))),
    sir_closed=("proportion", dict(beta=("Transmission rate", _RATE), gamma=("Recovery rate", _RATE))),
    sis_vaccination=("proportion", dict(beta=("Transmission rate", _RATE), gamma=("Recovery rate", _RATE), d=("Birth and death rate", _RATE),
                                        phi=("Vaccination rate", _RATE), sigma=("Relative susceptibility of vaccinated individuals", _NONE),
                                        theta=("Rate at which vaccine protection wanes", _RATE),
                                        alpha=("Fraction of newborns vaccinated", _NONE))),
    tb_reinfection=("people", dict(beta=("Probability of transmission per contact", _NONE), c=("Contact rate", _RATE),
                                   p=("Re-infection factor for latent individuals", _NONE), theta=("Relative susceptibility of recovered individuals", _NONE),
                                   sigma=("Fraction of re-infected recovered individuals who develop active TB at once", _NONE),
                                   q=("Fraction of new infections that develop active TB at once", _NONE),
                                   k=("Progression rate from latent to active TB", _RATE), r=("Recovery (treatment) rate", _RATE),
                                   mu=("Natural death rate", _RATE), mu_d=("TB-induced death rate", _RATE),
                                   Lambda=("Recruitment rate", "person/time"))),
    sirs_diff_mortality=("proportion", dict(beta=("Transmission rate", _RATE), gamma=("Recovery rate", _RATE),
                                            mu2=("Rate at which infected individuals return to susceptible", _RATE),
                                            mu3=("Immunity-loss rate (recovered to susceptible)", _RATE),
                                            nu=("Additional immunity-loss rate", _RATE))),
    cholera_two_pathways=("unspecified", dict(bI=("Direct (person-to-person) transmission rate", _RATE),
                                              bB=("Environmental (bacteria-to-person) transmission rate", _RATE), gamma=("Recovery rate", _RATE),
                                              d=("Birth and death rate", _RATE), x=("Bacteria shedding rate per infected individual", _RATE),
                                              Npop=("Total population size (scaled)", _NONE))),
    anthrax=("unspecified", dict(h_a=("Infection rate from spores", _RATE), h_c=("Infection rate from carcasses", _RATE),
                                 a=("Spore decay rate", _RATE), b=("Spore production rate per carcass", _RATE), g=("Disease-induced death rate", _RATE),
                                 d=("Natural death rate", _RATE), t=("Recovery rate of infected hosts", _RATE), k=("Carcass removal rate", _RATE),
                                 r=("Host birth rate", _RATE), K=("Carrying capacity", "pop"))),
    erlang_seir=("proportion", dict(beta=("Transmission rate", _RATE), sigma=("Overall latent rate (1 / mean latent period)", _RATE),
                                    gamma=("Overall recovery rate (1 / mean infectious period)", _RATE), mu=("Death rate", _RATE))),
    sirs_saturated_incidence=("individuals", dict(b=("Recruitment rate", "individual/time"), mu=("Natural death rate", _RATE),
                                                  beta=("Transmission coefficient", "1/(individual*time)"),
                                                  a=("Saturation constant", "1/individual"), c=("Disease-induced death rate", _RATE),
                                                  alpha=("Recovery rate", _RATE), gamma=("Immunity-loss rate", _RATE))),
    ross_macdonald=("proportion", dict(a=("Biting rate", _RATE), b=("Probability of infection per bite (vector to host)", _NONE),
                                       c=("Probability of infection per bite (host to vector)", _NONE), m=("Vectors per host", _NONE),
                                       r=("Host recovery rate", _RATE), mu=("Vector death rate", _RATE))),
    sirs_nonlinear_hopf=("individuals", dict(b=("Recruitment rate", "individual/time"), delta=("Natural death rate", _RATE),
                                             kappa=("Transmission coefficient (nonlinear incidence)", "1/(individual^2*time)"),
                                             alpha=("Saturation coefficient", "1/individual^2"), gamma=("Recovery rate", _RATE),
                                             nu=("Immunity-loss rate", _RATE))),
    malaria_sirs_tilahun=("people", dict(Lambda_h=("Human recruitment rate", "person/time"), Lambda_v=("Mosquito recruitment rate", "person/time"),
                                         alpha_h=("Human natural death rate", _RATE), alpha_v=("Mosquito death rate", _RATE),
                                         beta_h=("Mosquito-to-human transmission rate", _RATE), beta_v=("Human-to-mosquito transmission rate", _RATE),
                                         gamma_h=("Human recovery rate", _RATE), rho_h=("Disease-induced human death rate", _RATE),
                                         omega_h=("Human immunity-loss rate", _RATE))),
    malaria_partial_immunity=("people", dict(Lambda_h=("Human recruitment rate", "person/time"), Lambda_v=("Mosquito recruitment rate", "person/time"),
                                             mu_h=("Human natural death rate", _RATE), mu_v=("Mosquito death rate", _RATE),
                                             gamma_h=("Human recovery rate", _RATE), delta_h=("Disease-induced human death rate", _RATE),
                                             b=("Bites per mosquito per unit time", _RATE),
                                             beta_h=("Probability of infection per infectious bite (mosquito to human)", _NONE),
                                             beta_v=("Probability of infection per bite on an infectious human (human to mosquito)", _NONE),
                                             sigma=("Relative susceptibility of recovered people to reinfection", _NONE))),
    malaria_partial_immunity_mass_action=("people", dict(Lambda_h=("Human recruitment rate", "person/time"), Lambda_v=("Mosquito recruitment rate", "person/time"),
                                             mu_h=("Human natural death rate", _RATE), mu_v=("Mosquito death rate", _RATE),
                                             gamma_h=("Human recovery rate", _RATE), delta_h=("Disease-induced human death rate", _RATE),
                                             b=("Bites per mosquito per unit time", _RATE),
                                             beta_h=("Probability of infection per bite, scaled by population (mosquito to human)", "1/person"),
                                             beta_v=("Probability of infection per bite, scaled by population (human to mosquito)", "1/person"),
                                             sigma=("Relative susceptibility of recovered people to reinfection", _NONE))),
    malaria_chitnis=("people", dict(Lambda_h=("Human immigration rate", "person/time"), psi_h=("Human birth rate", _RATE), psi_v=("Mosquito birth rate", _RATE),
                                    sigma_vh=("Bites on humans per mosquito per unit time", _RATE),
                                    beta_hv=("Probability a bite from an infectious mosquito infects a human", _NONE),
                                    beta_vh=("Probability a bite on an infectious human infects a mosquito", _NONE),
                                    beta_vh_r=("Probability a bite on a recovered (carrier) human infects a mosquito", _NONE),
                                    nu_h=("Rate of leaving the latent stage in humans", _RATE), nu_v=("Rate of leaving the latent stage in mosquitoes", _RATE),
                                    gamma_h=("Human recovery rate", _RATE), delta_h=("Disease-induced human death rate", _RATE),
                                    rho_h=("Human immunity-loss rate", _RATE),
                                    mu1_h=("Density-independent human death and emigration rate", _RATE),
                                    mu2_h=("Density-dependent human death rate coefficient", "1/(person*time)"),
                                    mu1_v=("Density-independent mosquito death rate", _RATE),
                                    mu2_v=("Density-dependent mosquito death rate coefficient", "1/(person*time)"))),
    malaria_chitnis_2006=("people", dict(Lambda_h=("Human immigration rate", "person/time"), psi_h=("Human birth rate", _RATE), psi_v=("Mosquito birth rate", _RATE),
                                         sigma_v=("Bites a mosquito would make on humans per unit time if humans were freely available", _RATE),
                                         sigma_h=("Maximum number of mosquito bites a human can receive per unit time", _RATE),
                                         beta_hv=("Probability a bite from an infectious mosquito infects a human", _NONE),
                                         beta_vh=("Probability a bite on an infectious human infects a mosquito", _NONE),
                                         beta_vh_r=("Probability a bite on a recovered (carrier) human infects a mosquito", _NONE),
                                         nu_h=("Rate of leaving the latent stage in humans", _RATE), nu_v=("Rate of leaving the latent stage in mosquitoes", _RATE),
                                         gamma_h=("Human recovery rate", _RATE), delta_h=("Disease-induced human death rate", _RATE),
                                         rho_h=("Human immunity-loss rate", _RATE),
                                         mu1_h=("Density-independent human death and emigration rate", _RATE),
                                         mu2_h=("Density-dependent human death rate coefficient", "1/(person*time)"),
                                         mu1_v=("Density-independent mosquito death rate", _RATE),
                                         mu2_v=("Density-dependent mosquito death rate coefficient", "1/(person*time)"))),
    dengue_esteva_vargas=("individuals", dict(mu_h=("Human birth and death rate", _RATE), mu_v=("Mosquito death rate", _RATE),
                                              A=("Mosquito recruitment rate (adults entering the population)", "individual/time"),
                                              b=("Bites per mosquito per unit time", _RATE),
                                              beta_hv=("Probability a bite from an infectious mosquito infects a human", _NONE),
                                              beta_vh=("Probability a bite on an infectious human infects a mosquito", _NONE),
                                              gamma_h=("Human recovery rate", _RATE), N_h=("Constant human population size", "individual"),
                                              m=("Alternative hosts available as blood sources (0: all bites on humans)", "individual"))),
    cholera_codeco=("individuals", dict(H=("Constant human population size", "individual"), n=("Human birth and death rate", _RATE),
                                        a=("Rate of exposure to contaminated water", _RATE),
                                        K=("Bacterial concentration giving a 50% chance of infection (cells/ml; counted as a population unit here)", "pop"),
                                        r=("Recovery rate", _RATE), nb=("Growth rate of the bacteria in water", _RATE),
                                        mb=("Loss rate of the bacteria in water", _RATE),
                                        e=("Bacteria added to the water per infected person (cells/ml per day; the unit check treats concentration as a count)", _RATE))),
    hiv_anderson=("individuals", dict(B=("Recruitment rate into the susceptible class", "individual/time"), mu=("Natural death rate", _RATE),
                                      beta=("Probability of transmission per sexual partnership", _NONE), c=("New sexual partners per unit time", _RATE),
                                      v=("Rate at which infected individuals leave the infectious stage (1 / mean incubation period)", _RATE),
                                      p=("Fraction of infected individuals who develop AIDS", _NONE, 0.0, 1.0),
                                      d=("Extra death rate of people with AIDS", _RATE))),
    sidarthe=("proportion", dict(alpha=("Transmission rate from contact with undetected infected without symptoms (I)", _RATE),
                                 beta=("Transmission rate from contact with diagnosed infected without symptoms (D)", _RATE),
                                 gamma=("Transmission rate from contact with undetected symptomatic cases (A)", _RATE),
                                 delta=("Transmission rate from contact with diagnosed symptomatic cases (R)", _RATE),
                                 epsilon=("Detection rate of asymptomatic cases", _RATE), theta=("Detection rate of symptomatic cases", _RATE),
                                 zeta=("Rate at which undetected cases develop symptoms", _RATE), eta=("Rate at which diagnosed cases develop symptoms", _RATE),
                                 mu=("Rate at which undetected symptomatic cases develop life-threatening symptoms", _RATE),
                                 nu=("Rate at which diagnosed symptomatic cases develop life-threatening symptoms", _RATE),
                                 tau=("Mortality rate of life-threatened patients", _RATE), lam=("Recovery rate of undetected asymptomatic cases (lambda in the paper)", _RATE),
                                 rho=("Recovery rate of diagnosed asymptomatic cases", _RATE), kappa=("Recovery rate of undetected symptomatic cases", _RATE),
                                 xi=("Recovery rate of diagnosed symptomatic cases", _RATE), sigma=("Recovery rate of life-threatened patients", _RATE))),
    ebola_legrand=("individuals", dict(a=("Rate of leaving the incubation period (1 / incubation period)", _RATE),
                                       c_h=("Rate of hospitalisation of community cases (1 / time from onset to hospitalisation)", _RATE),
                                       c_d=("Rate of death of non-hospitalised cases (1 / time from onset to death)", _RATE),
                                       c_i=("Rate of recovery of non-hospitalised cases (1 / time from onset to recovery)", _RATE),
                                       c_f=("Burial rate (1 / time from death to burial)", _RATE),
                                       c_dh=("Rate of death of hospitalised cases (1 / time from hospitalisation to death)", _RATE),
                                       c_ih=("Rate of recovery of hospitalised cases (1 / time from hospitalisation to recovery)", _RATE),
                                       h1=("Probability that a community case is hospitalised", _NONE, 0.0, 1.0),
                                       d1=("Probability of death among non-hospitalised cases", _NONE, 0.0, 1.0),
                                       d2=("Probability of death among hospitalised cases", _NONE, 0.0, 1.0),
                                       bI=("Transmission coefficient in the community", _RATE), bH=("Transmission coefficient in hospital", _RATE),
                                       bF=("Transmission coefficient at traditional burials", _RATE))),
)

def _siq_meta(kind):
    d = dict(A=("Recruitment rate of susceptibles (births and immigration; A/d is the carrying capacity, 1 here)", _RATE),
             d=("Natural death rate", _RATE), beta=("Contact rate (adequate contacts per person per unit time)", _RATE),
             gamma=("Rate at which infectious people not quarantined " + ("return to susceptible" if kind == "S" else "recover (move to removed)"), _RATE),
             delta=("Rate at which infectious people go into quarantine", _RATE),
             epsilon=("Rate at which quarantined people " + ("return to susceptible" if kind == "S" else "move to removed"), _RATE))
    if kind == "S":
        d["alpha"] = ("Extra death rate caused by the disease (in I and in Q)", _RATE)
    else:
        d["alpha1"] = ("Extra death rate caused by the disease in I", _RATE)
        d["alpha2"] = ("Extra death rate caused by the disease in Q", _RATE)
    return ("proportion", d)


_META.update({k: _siq_meta(v[0]) for k, v in _SIQ_WHERE.items()})
_META.update(tb_feng_exogenous=("individuals", dict(
    beta=("Probability of infection per contact with an infectious person", _NONE, 0.0, 1.0), c=("Contact rate per person", _RATE),
    p=("Level of reinfection of latently infected people (1 = as likely as a first infection)", _NONE),
    sigma=("Relative susceptibility of effectively treated people (1 = fully susceptible)", _NONE, 0.0, 1.0),
    mu=("Natural death rate", _RATE), k=("Rate at which latent infections become infectious", _RATE),
    d=("Extra death rate caused by the disease", _RATE), r=("Treatment rate of infectious people", _RATE),
    Lambda=("Recruitment rate of susceptibles", "individual/time"))))
_META.update(cholera_tien_earn=("proportion", dict(
    betaI=("Person-to-person transmission rate", _RATE), betaW=("Person-water-person transmission rate (includes shedding and water contact)", _RATE),
    gamma=("Recovery rate", _RATE), xi=("Decay rate of the pathogen in the water", _RATE), mu=("Birth and death rate (zero: no demography)", _RATE))))
_META.update(sepia_gatto=("individuals", dict(
    betaP=("Transmission rate of presymptomatic infectious people (P)", _RATE), betaI=("Transmission rate of people with heavy symptoms (I)", _RATE),
    betaA=("Transmission rate of asymptomatic or mildly symptomatic people (A)", _RATE), deltaE=("Rate at which exposed people become presymptomatic infectious", _RATE),
    deltaP=("Rate at which presymptomatic people develop symptoms (I or A)", _RATE), eta=("Rate at which people with heavy symptoms are isolated (hospital or home)", _RATE),
    gammaI=("Recovery rate of people with heavy symptoms", _RATE), alphaI=("Death rate of people with heavy symptoms", _RATE),
    gammaA=("Recovery rate of asymptomatic or mildly symptomatic people", _RATE), gammaH=("Recovery rate of hospitalised people", _RATE),
    alphaH=("Death rate of hospitalised people", _RATE), gammaQ=("Recovery rate of people quarantined at home", _RATE),
    sigma=("Probability that a presymptomatic person develops heavy symptoms", _NONE, 0.0, 1.0),
    zeta=("Fraction of isolated heavy-symptom cases quarantined at home (the rest are hospitalised)", _NONE, 0.0, 1.0))))
_SILAL = dict(
    beta=("Contact rate (the paper's 10 per annum, converted to per week)", _RATE), r1=("Rate of leaving the latent stage (1 / latency of 1 week)", _RATE),
    r2=("Rate of becoming infectious after symptoms (1 / 1 week)", _RATE), rt=("Treatment-seeking rate (1 / time to seek treatment of 0.5 week)", _RATE),
    rq=("Drug recovery rate (1 / drug recovery period of 1 week)", _RATE), rd=("Natural recovery rate (1 / natural recovery period of 12 weeks)", _RATE),
    p=("Probability of treatment", _NONE, 0.0, 1.0))
_META.update(silal_slbi_treatment=("people", _SILAL), silal_slbi_alternate=("people", _SILAL))
for _n, _m in _META.items():
    globals()[_n] = _declared(globals()[_n], _m)
TEMPLATES.update({_n: globals()[_n] for _n in _META})
