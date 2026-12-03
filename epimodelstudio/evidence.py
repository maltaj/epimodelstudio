"""Evidence record for each library model: what kind of source the template follows, which publication introduced the model,
and which published numbers the tests reproduce.

Fields
  evidence    kind of source the template follows: peer_reviewed | review | thesis | preprint | textbook | adaptation
  followed    the source the equations were taken from
  primary     the first publication of the model, or None when there is no single original
  same        True when `followed` is the first publication
  checked     True only when the primary source was looked up and confirmed (existence, authors, journal); it does NOT mean
              that the template was compared line by line with that paper (see `compared`)
  compared    True when the template's equations were compared with the paper (the paper's own printed results are reproduced)
  reproduced  published results the test suite reproduces (empty when none is tested)
  notes       known differences, typos found in the source, limits
Nothing here is a claim about parameter values being realistic: the built-in parameter values are illustrative unless a note says
they equal a published table.
"""

KINDS = {
    "peer_reviewed": "Peer-reviewed paper",
    "review": "Review or book chapter",
    "textbook": "Textbook model",
    "thesis": "Thesis",
    "preprint": "Preprint",
    "adaptation": "Adaptation of a published model",
}


def _r(evidence, followed, primary, same=False, checked=False, compared=False, reproduced=(), notes=""):
    return dict(evidence=evidence, followed=followed, primary=primary, same=same, checked=checked, compared=compared,
                reproduced=list(reproduced), notes=notes)


EVIDENCE = dict(
    silal_slbi_treatment=_r('peer_reviewed',
        'Silal, Little, Barnes & White (2016), Health Systems 5(3):178-191, Appendix A, Model 3',
        'Silal, Little, Barnes & White (2016), Health Systems 5(3):178-191, Appendix A, Model 3',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed Appendix A equations for Model 3, with the periods of Table 1 turned into rates.'),
            ('Without treatment (p = 0) the threshold is R0 = beta x 12 weeks = 2.30, and the endemic prevalence is 1 - 1/R0 = 565 per 1000 (the '
             "paper's figure shows about 570, read from the plot)."),
        ],
        notes=("The original was read on 26 Nov 2026 and Appendix A was checked against the engine. The paper gives beta as 10 per annum and every period "
               "in weeks; the engine converts beta to per week. Models 2 and 4 of the paper contain a fixed time delay and are not in the library. The "
               "treatment-scenario figures of the paper were not compared. The parameter values are those of Table 1 (p = 0.1 here; the paper uses 0, 0.1, "
               "0.5 and 1)."),),
    silal_slbi_alternate=_r('peer_reviewed',
        'Silal, Little, Barnes & White (2016), Health Systems 5(3):178-191, Appendix A, Model 6',
        'Silal, Little, Barnes & White (2016), Health Systems 5(3):178-191, Appendix A, Model 6',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed Appendix A equations for Model 6.'),
            ('At p = 0 it coincides with Model 3 (the paper says the stratified models collapse to the unstratified ones when p = 0).'),
        ],
        notes=("The original was read on 26 Nov 2026 and Appendix A was checked against the engine. Treatment is applied once, at infection (a fraction p of "
               "new infections is destined to be treated), instead of per unit time as in Model 3, so the same parameters give a different R0 and endemic "
               "level; this is the paper's point about sensitivity to model structure."),),
    sir_closed=_r('peer_reviewed',
        'Kermack & McKendrick (1927), Proc. R. Soc. A 115:700-721',
        'Kermack & McKendrick (1927), Proc. R. Soc. A 115:700-721',
        same=True, checked=True, compared=True,
        reproduced=[
            ('final-size relation'),
            ('conservation of the total population'),
            ('line of equilibria'),
        ],),
    sir_demography=_r('review',
        'Hethcote (2000), SIAM Review 42(4):599-653 (a survey)',
        None,
        compared=True,
        reproduced=[
            ('R0 = beta/(gamma+mu)'),
            ('endemic equilibrium'),
            ('Jacobian eigenvalues'),
        ],
        notes=('Standard textbook model with no single original paper.'),),
    seir_demography=_r('review',
        'Hethcote (2000), SIAM Review 42(4):599-653 (a survey)',
        None,
        compared=True,
        reproduced=[
            ('next-generation R0 with two infected compartments'),
        ],
        notes=('Standard textbook model with no single original paper.'),),
    erlang_seir=_r('peer_reviewed',
        'Wearing, Rohani & Keeling (2005), PLoS Medicine 2(7):e174',
        'Wearing, Rohani & Keeling (2005), PLoS Medicine 2(7):e174',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The model structure as the paper describes it: m latent stages (each leaving at rate m*sigma) and n infectious stages (each '
             'leaving at rate n*gamma), with infection beta S I/N. Setting infectious_stages = 1 gives the earlier model with an exponential '
             'infectious period.'),
            ('Equation (4), which links R0 to the early growth rate, for several (m, n), and its special cases (m = n = 1, and no latent class).'),
            ("The paper's statements: a larger n lowers the R0 you estimate from a growth rate, a larger m raises it, and ignoring the latent "
             'period lowers it. Also the two grey surfaces of Fig. 2A (about 8.5 and 15).'),
            ('The SEIR estimate R0 = 16.9 (m = n = 2, 1/sigma = 2.6 days, 1/gamma = 2.1 days, growth rate 1.0837 per day).'),
            ('Fig. 1B in qualitative terms: for the same R0 and mean infectious period, a gamma-distributed infectious period gives a higher, '
             'earlier and shorter epidemic.'),
            ('The analytic R0 with births and deaths, beta (m sigma/(m sigma + mu))^m (1 - q^n)/mu, where q = n gamma/(n gamma + mu), and the '
             'earlier one-stage form.'),
        ],
        notes=("The original was read on 18 Nov 2026. The model equations are in the paper's supplement (Protocol S1), which was not available, so"
               ' the template follows the description in the main text. Finding: the paper prints R0 = 4.38 for the exponential SIR model (1/gamma'
               ' = 2.2 days, growth rate 1.0837 per day), but equation (4) gives 3.38 from those inputs. 4.38 would need 1/gamma = 3.12 days, so '
               "it is most likely a misprint. The library template includes births and deaths (mu), while the paper's growth-rate relation (4) "
               'holds for mu = 0. Not in the library: the contact-tracing and isolation model (Fig. 4) and the influenza fits (Fig. 3: R0 3.74 for'
               ' the SIR fit, 35.9 for the SEIR fit). The default parameter values are illustrative. PLoS Medicine later printed a correction to '
               'one equation of the paper (DOI 10.1371/journal.pmed.0020320).'),),
    sis_vaccination=_r('peer_reviewed',
        'Kribs-Zaleta & Velasco-Hernandez (2000), Mathematical Biosciences 164:183-201',
        'Kribs-Zaleta & Velasco-Hernandez (2000), Mathematical Biosciences 164:183-201',
        same=True, checked=True, compared=True,
        reproduced=[
            ("The printed model (1) with N = 1, where the paper's sigma is the vaccine efficiency multiplier. It also includes the fraction "
             "alpha of newborns vaccinated from Section 3.3 (the paper's kappa, default 0)."),
            ('R(phi) = beta (mu+theta+sigma phi) / ((mu+gamma)(mu+theta+phi)), also with kappa. R(0) = R0 and R(phi) <= R0.'),
            ('The equilibria are the roots of the printed quadratic f(x) = A x^2 + B x + C (A = -beta sigma, B and C as printed). Lemma 2 holds:'
             ' one endemic state for R(phi) > 1, two for R(phi) < 1 exactly when beta > max(beta_a, beta_b), none otherwise (800 random '
             'parameter sets covering all three cases).'),
            ("The saddle-node value R^c(phi), where the discriminant vanishes at beta = beta_b. The thresholds beta'_0, beta_0, beta_a, beta_b, "
             'beta_c, their order, and the rewritten inequality (a).'),
            ("Backward bifurcation exactly when h~ > 0, that is beta > beta_c. The tool's bifurcation coefficient has the same sign."),
            ('Lemma 1 (R0 < 1: the disease-free point attracts every start) and Theorem 1 (bistability: the larger root is stable, the smaller '
             'is a saddle, and the disease-free point competes with the larger one).'),
        ],
        notes=('The original was read on 18 Nov 2026 and the formulas were checked against it. The library template was first taken from Arino, '
               'Cooke, van den Driessche & Velasco-Hernandez (2004), eq. (8). It equals the original model (1), and the newborn-vaccination '
               "fraction alpha is the paper's own kappa from Section 3.3 (the paper credits it to Hadeler and van den Driessche). Not in the "
               'library: the two-group model (2) (Theorem 3), model (3) where a fraction of recovering infecteds become immune, and model (4) with'
               ' disease death and recruitment k, whose Fig. 4 (mu = 0.01, gamma = 0, theta = 0.01, sigma = 0.02, delta = 0.11, k = 10, beta = '
               "3.27) shows bistability numerically. The paper's global results (Lemma 1, Theorem 1, Theorem 4) rest on a priori estimates, "
               'Poincare-Bendixson and centre-manifold arguments. The tool does not reproduce those proofs. It checks the same facts numerically '
               'at your values, and it proves local stability of the endemic points only through eigenvalues. The paper settles their stability '
               'through the bifurcation structure. Model (1) has no printed numbers, so the default parameter values are illustrative (they put '
               'R(phi) above 1, which gives a single endemic state).'),),
    tb_feng_exogenous=_r('peer_reviewed',
        'Feng, Castillo-Chavez & Capurro (2000), Theor. Popul. Biol. 57:235-247, system (1.1)',
        'Feng, Castillo-Chavez & Capurro (2000), Theor. Popul. Biol. 57:235-247, system (1.1)',
        same=True, checked=True, compared=True,
        reproduced=[
            ('R0 = (beta c/(mu+r+d)) k/(mu+k), which does not depend on p.'),
            ('The threshold p0 of (2.1).'),
            ('Fig. 2: the stable endemic level 795 and the bistability.'),
        ],
        notes=('The paper was read on 18 Nov 2026 and the formulas were checked against it. Finding: Fig. 2 prints mu = 0.016 with Lambda = 417 '
               '(population 25,000). The printed numbers (I = 795, R0 = 0.87, p0 = 0.30) follow from mu = 1/60 (0.01667) with beta*c = 8. With mu '
               '= 0.016 the stable endemic level only reaches about 795 for a larger beta*c (R0 = 0.90). The paper only fixes the product beta*c, '
               'so the split into beta and c is a choice. Starting with 3000 infectious people the disease dies out, and with 6000 it reaches '
               'the endemic level.'),),
    tb_reinfection=_r('peer_reviewed',
        'Wangari & Stone (2018), PLoS ONE 13(3):e0194256, eq. (1)',
        'Feng, Castillo-Chavez & Capurro (2000), exogenous reinfection in tuberculosis (original model: tb_feng_exogenous)',
        checked=True, compared=True,
        reproduced=[
            ("The critical vaccination level equals the paper's eq. (13) to about 15 digits."),
        ],
        notes=('The paper quotes p_c = 0.0639, which is about 1.2% away from its own eq. (13) (0.06468). This version follows the later extension '
               '(recurrent TB). The original model is tb_feng_exogenous.'),),
    sirs_diff_mortality=_r('preprint',
        'arXiv:1112.2662, reduced system (2)/(5)',
        None,
        compared=True,
        reproduced=[
            ('Global stability by the Lyapunov template.'),
        ],
        notes=('The primary source has not been looked up yet. The Lyapunov derivative printed in the paper differs from the exact derivative.'),),
    cholera_tien_earn=_r('peer_reviewed',
        'Tien & Earn (2010), Bulletin of Mathematical Biology 72:1506-1533, scaled SIWR system (2)',
        'Tien & Earn (2010), Bulletin of Mathematical Biology 72:1506-1533, scaled SIWR system (2)',
        same=True, checked=True, compared=True,
        reproduced=[
            ("The printed system (2): the vector field is equal at random states. It keeps the paper's own pathogen decay rate xi."),
            ('R0 = (betaI + betaW)/(gamma + mu), obtained through the printed F and V^-1, equations (6a), (6b) and (7).'),
            ('The endemic state (8) and its local stability: the Jacobian (20), the coefficients a1, a2, a3 of (21), and a1 a2 - a3 > 0.'),
            ('The growth rate (9), its relation (12) to R0, Proposition 1 with the bounds (19), and Proposition 2 with its derivative (17).'),
            ('Proposition 3 (global stability of the endemic state), checked numerically: the Lyapunov function (24) decreases along solutions.'),
            ('The final outbreak size (27) and its extension (28) for an initial pathogen load, and the quasi-steady-state reduction (29).'),
            ('The numbers printed for Figs. 2 and 3: R0 of 9.3 and 4.5, and 2.7 and 2.6, and infectious periods of 12.6 and 22.5 days.'),
        ],
        notes=("The original was read on 18 Nov 2026 and the equations were checked against it. The defaults are the paper's Fig. 3 values: betaI "
               '= betaW = 0.1072, gamma = 0.0793 and xi = 0.0333 per day, mu = 0, start s0 = 0.99, i0 = 0.01, w0 = 0, over 258 days. That is an '
               'epidemic without births and deaths, so set mu above zero if you want an endemic state. The library used to have '
               'cholera_two_pathways, taken from the primer by van den Driessche (2017). It is the special case xi = mu of this model. The new '
               "template keeps xi free, which the paper's comparison of SIR and SIWR models depends on. Not in the library: the extension with "
               'several infected stages (Appendix, equations A.2 to A.8), the Latin-square fitting experiments of Section 4.2 (Figs. 4 to 6), and '
               "the model with a rescaled N. The proof of Proposition 3 is the authors' own. The report lists it under 'stated in the source' and "
               'the tool does not reproduce it, but it checks the same fact numerically at your values.'),),
    cholera_two_pathways=_r('review',
        'van den Driessche (2017), Sec. 6.1 (after Tien & Earn)',
        'Tien & Earn (2010), Bulletin of Mathematical Biology 72:1506-1533',
        checked=True, compared=True,
        reproduced=[
            ('The next-generation R0 with several compartments, for both ways of splitting the infection flows.'),
            ('It is the special case of the Tien & Earn SIWR model where the pathogen decay rate equals the death rate (xi = mu). The '
             'trajectories of S, I and R agree, and w = d B/(shedding).'),
        ],
        notes=('Kept as the version from the primer, which also shows the second way of splitting the infection flows. The original paper has its '
               'own decay rate xi. Use cholera_tien_earn to follow it. Codeco (2001) is a separate original (aquatic reservoir).'),),
    anthrax=_r('review',
        'van den Driessche (2017), Sec. 7 (after Saad-Roy et al.)',
        None,
        compared=True,
        reproduced=[
            ('The next-generation R0 with several compartments (hosts, spores, carcasses).'),
        ],
        notes=('The primary source has not been looked up yet. The signs in the spore and carcass equations were reconstructed from extracted '
               'text.'),),
    sirs_saturated_incidence=_r('peer_reviewed',
        'Nonlinear Analysis: Modelling and Control (Vilnius), system (1)',
        'Capasso & Serio (1978), Mathematical Biosciences 42 (saturated incidence, cholera in Bari)',
        checked=True, compared=True,
        reproduced=[
            ('R0 does not depend on the saturation constant.'),
            ('The endemic equilibrium (in its corrected form).'),
        ],
        notes=('The printed I* in the paper has (beta + a) where the equilibrium equations give (beta + a*mu). The two agree only at mu = 1. The '
               "engine agrees with the corrected form. The SIRS model with disease death is the paper's own. Capasso & Serio introduced the "
               'incidence form.'),),
    ross_macdonald=_r('peer_reviewed',
        'Iiyambo (2017), system (1)',
        None,
        compared=True,
        reproduced=[
            ('The endemic equilibrium with two conserved populations.'),
        ],
        notes=("There is no single original: Ross developed two models and Macdonald a third. The engine's R0 equals the square root of the "
               "paper's two-generation R0, so the threshold is the same."),),
    sirs_nonlinear_hopf=_r('peer_reviewed',
        'Ruan & Wang (2003), Journal of Differential Equations 188:135-163, model (1.1) (l = h = 2)',
        'Ruan & Wang (2003), Journal of Differential Equations 188:135-163, model (1.1) (l = h = 2)',
        checked=True, compared=True,
        reproduced=[
            ('The printed model (1.1) with l = h = 2 (B = delta N0), not the reduced plane system (1.2)/(1.3). The rescaling p, A, m, q is the '
             "paper's."),
            ('The reproduction number is zero, and the two endemic equilibria of (2.1) match to 1e-9. The lower one is a saddle and the upper '
             'one has a positive determinant.'),
            ('Theorem 2.1: the upper state is stable for A^2 > A_c^2, and unstable when m > 1, q > (2mp+1)/(m-1) and A^2 < A_c^2 (random '
             'parameter sets).'),
            ('The worked example of Section 4 (d = 0.8, nu = 1.2, gamma = 7.2, a = 0.1, k = 1): no endemic state below N0 = 13.14534138, the '
             'upper state is unstable up to 13.97187651 and stable beyond.'),
            ('The Hopf critical value and frequency, to all printed digits (Tang et al. 2008 restate the same model).'),
        ],
        notes=('The original was read on 18 Nov 2026. The template was first taken from Tang, Huang, Ruan & Zhang (2008), who study the same class'
               ' of models. Not reproduced: the global results (no limit cycle under Theorems 2.2 and 2.4, uniqueness under Theorem 2.8, two limit'
               ' cycles in Theorem 2.9), the direction and stability of the cycle born at the Hopf point (Theorem 2.6, through the coefficient '
               'printed as (2.8)), and the Bogdanov-Takens analysis of Section 3. The paper proves these with its own phase-plane arguments and '
               'the tool does not repeat them. The default parameter values are illustrative. The disease-free state is stable for every parameter'
               ' set because the reproduction number is zero, but the disease can still persist from large starts.'),),
    malaria_sirs_tilahun=_r('preprint',
        'Tilahun, arXiv:1707.00924 (SIRS malaria, standard incidence)',
        None,
        compared=True,
        notes=("The primary source has not been looked up yet. The paper's condition for global stability has not been verified."),),
    malaria_partial_immunity=_r('peer_reviewed',
        'Abstract and Applied Analysis 2013, article 405258, system (1)',
        None,
        compared=True,
        notes=('The primary source has not been looked up yet. Standard incidence. The model shows backward bifurcation.'),),
    malaria_partial_immunity_mass_action=_r('peer_reviewed',
        'Abstract and Applied Analysis 2013, article 405258, system (25)',
        None,
        compared=True,
        notes=('The primary source has not been looked up yet. Mass-action incidence. The paper proves global stability of the disease-free state '
               'when R <= 1.'),),
    cholera_codeco=_r('peer_reviewed',
        "Codeco (2001), BMC Infectious Diseases 1:1 (open access), reconstructed from the paper's text",
        'Codeco (2001), BMC Infectious Diseases 1:1',
        checked=True,
        reproduced=[
            ('The critical susceptible numbers S_C = 13,200 and 6,600 (Table 2), exactly.'),
            ('R0 = H/S_C.'),
            ('The disease only persists above the threshold.'),
            ('R0 grows without bound as the bacterial loss rate approaches the growth rate.'),
        ],
        notes=('The printed equations (1a-1c, 5, 8) could not be read from the file, so they were rebuilt from the text. The only confirmation is '
               'that both printed S_C values come out exactly. Recovered people are not tracked. The paper gives only nb - mb = -0.33 for its '
               'examples, so the split used here (nb = 0.1, mb = 0.43) is a choice. The endemic infected number was derived here and is not printed in the paper. The '
               "defaults are the paper's community 2. Communities 1 and 3 need a = 0.5 and n = 0.001. The unit check treats the bacterial "
               'concentration as a count.'),),
    dengue_esteva_vargas=_r('peer_reviewed',
        'Esteva & Vargas (1998), Mathematical Biosciences 150:131-151',
        'Esteva & Vargas (1998), Mathematical Biosciences 150:131-151',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed system (1), including the number m of alternative hosts (default 0, as in every figure of the paper).'),
            ("R0 of eq. (5) and R0~ = sqrt(R0). The engine's next-generation R0 equals the second."),
            ('The disease-free point and the eigenvalues of DF(E1), eq. (8), and the Lyapunov derivative of eq. (10).'),
            ('The endemic point E2 of eq. (7) is an equilibrium. The coefficients A, B, C of eq. (12) and AB > C (Routh-Hurwitz), also with m > '
             '0.'),
            ('The printed numbers: R0 = 0.84 and 10.5 (R0~ = 0.91 and 3.24), endemic fractions 0.095, 0.00028 and 0.00057, M = 3494, period 2.77'
             ' years.'),
            ('No backward bifurcation.'),
        ],
        notes=('The original was read on 18 Nov 2026 and the equations were checked against it. The defaults are the values of Fig. 1(c) and (d). '
               "The paper gives no initial conditions for them, so the model starts with one infected human and runs for 2000 days. The paper's "
               'figure runs 15,000 days. After the first epidemic the infected fall far below one individual and come back after about 3,300 days.'
               ' The integrators then disagree about when they come back, so the solver-agreement check fails beyond about 3,500 days. Small '
               'discrepancies in the paper: Section 4 says R0 = 10.6 for Fig. 1(c) and (d) while the caption says 10.5 (the formula gives 10.50). '
               "The printed endemic fractions 0.00028 and 0.00057 are the tool's 0.000289 and 0.000579 truncated. The printed R0~ = 0.91 is "
               'sqrt(0.84) = 0.917 truncated. A later restatement (Yaacob 2007) prints an endemic fraction x0 that is not an equilibrium, while '
               "the original's S_H* of eq. (7) is. The restatements swap the names beta_H and beta_V. The template follows the paper (beta_hv, "
               "vector to human, is beta_H, and beta_vh, human to vector, is beta_V). The paper's Theorem 4.1 (global stability through "
               "competitive systems and compound matrices) is the authors' own proof and is not reproduced. It shows the disease-free point is "
               'globally stable for R0 <= 1 using the Lyapunov function (9).'),),
    hiv_anderson=_r('peer_reviewed',
        'Anderson, Medley, May & Johnson (1986), IMA J. Math. Appl. Med. Biol. 3:229-263',
        'Anderson, Medley, May & Johnson (1986), IMA J. Math. Appl. Med. Biol. 3:229-263',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The four printed equations (4.9a-d), term by term: recruitment, natural death mu, force of infection beta*c*Y/N, exit from the '
             'infectious class at rate v with fraction p going to AIDS, AIDS death rate d, and N = X + Y + A + Z.'),
            ('R0 = beta*c*D with D = 1/v, and growth rate beta*c - v, for the model without recruitment and deaths (printed equations 4.3-4.6). '
             'With deaths, R0 is beta*c/(mu + v).'),
            ('At the endemic state the susceptible fraction equals 1/R0.'),
            ('No endemic state below the threshold, and a forward bifurcation.'),
            ('The Fig. 10 setting (the defaults): the seropositive fraction peaks near 0.95 and AIDS incidence peaks 13 to 15 years after '
             'introduction, as printed.'),
        ],
        notes=("The original was read on 18 Nov 2026 and the printed equations (4.9) were checked against the page. Letters: the paper's X, Y, A, "
               "Z are S, I, A, P here (P rather than N, because N is the total population). The template is the paper's Section 4.2 model only, "
               'with homogeneous mixing, one average partner number c and a constant rate v of leaving the infectious class. It does not include '
               'the variable incubation period of Section 4.3 (equations 4.11), differences in sexual activity (Section 5), or a latent period '
               '(the paper also ignores it). The paper models homosexual men in large cities. The equations are generic, but the parameter ranges '
               "are for that group. The printed definition R0 = beta*c*D holds without deaths. The paper's Fig. 10 gives R0 = 5.15 without saying "
               "which form was used. The default parameter values are the paper's Fig. 10 values (D = 5 years, p = 0.3, d = 1, mu = 1/32 per year,"
               ' N(0) = 100,000, recruitment 1333.3 per year, so the population falls toward 1333.3/mu = 42,667). Only beta*c is not printed. '
               "The values beta = 0.119 and c = 10 were chosen so that the engine's R0 = beta*c/(mu + v) equals the paper's 5.15. The paper and May and Anderson "
               '(Nature 326:137-142, 1987, read on 17 Nov) put R0 at about 5 to 6. At the defaults the seropositive fraction peaks near 0.95, '
               "because the model has no behaviour change or differences between people, as in the paper's Fig. 10. The infected compartments are "
               'I, A and P (everyone living with HIV), so the outcome measures count all of them. An earlier citation, May and Anderson, Phil. '
               'Trans. R. Soc. B 321 (1987) 565-607, was not re-read.'),),
    sepia_gatto=_r('adaptation',
        'One-community version of the SEPIA model of Gatto, Bertuzzo, Mari, Miccoli, Carraro, Casagrandi & Rinaldo (2020), PNAS '
        '117(19):10484-10491, eq. [1] (the paper couples 107 provinces by mobility)',
        'Gatto, Bertuzzo, Mari, Miccoli, Carraro, Casagrandi & Rinaldo (2020), PNAS 117(19):10484-10491',
        checked=True, compared=True,
        reproduced=[
            ('The nine compartments and the printed system [1], with force of infection (betaP P + betaI I + betaA A)/(S+E+P+I+A+R).'),
            ('The Table 2 medians: 1/deltaE 3.32 days, 1/deltaP 0.75 days, 1/eta 4.05 days, 1/gammaI 14.32 days, 1/alphaI 24.23 days, '
             'betaA/betaP 0.033, betaI/betaA 1.03.'),
            ('The fixed values from the Methods: sigma 0.25, zeta 0.4, gammaQ = gammaI = gammaH, gammaA = 2 gammaI, alphaH = alphaI.'),
            ('R0 = 3.60 for one community, from the next-generation matrix. betaP is the only value that was chosen (3.7857 per day).'),
        ],
        notes=("The original was read on 18 Nov 2026 and the equations were checked against it. This is not the paper's full model. The "
               '107-province mobility network, the contact matrices, the step reductions of the transmission rates after 24 Feb and 8 Mar 2020, '
               "and the parameter estimation (MCMC) are not in the library. So the paper's own results (its figures, the 45% reduction of "
               'transmission, about 200,000 averted hospitalizations) cannot be reproduced here. Changes and findings: (1) The printed equation '
               'for R has no term gammaQ Q, although the quarantined recover at rate gammaQ and the text says recovered people go to R. The flow Q to R was added, '
               'because as printed the model would lose people. (2) The printed R0 = rho(G_P + G_I + G_A) lacks the weights sigma'
               ' and 1 - sigma on the I and A routes. For one community it would give about 4.09 against the next-generation value 3.60 (the SI '
               'Appendix, which was not at hand, defines the matrices in full). (3) The upper confidence bound of betaA/betaP in Table 2 (0.0036) '
               'is below its median, so it is a misprint. The default start (one exposed person in 60 million) is a choice.'),),
    sidarthe=_r('peer_reviewed',
        'Giordano, Blanchini, Bruno, Colaneri, Di Filippo, Di Matteo & Colaneri (2020), Nature Medicine 26(6):855-860',
        'Giordano, Blanchini, Bruno, Colaneri, Di Filippo, Di Matteo & Colaneri (2020), Nature Medicine 26(6):855-860',
        same=True, checked=True, compared=True,
        reproduced=[
            ('All six printed R0 values (2.38, 1.66, 1.80, 1.60, 0.99, 0.85) from the printed parameter sets.'),
            ('R0 of eq. 18 equals the next-generation number (the factor delta multiplies both terms that end in R).'),
            ('Stability of the infection-free states: asymptotically stable exactly when S-bar is below S-bar* = 1/R0 (Proposition 1).'),
            ('The long-run susceptible fraction stays below S-bar* (Proposition 2), and the total S + H + E is conserved.'),
        ],
        notes=("The paper is open access (PubMed Central and the authors' page). The equations were garbled when the text was extracted from the "
               'file. They were reconstructed and confirmed by mass conservation and by the six printed R0 values, not by eye on the typeset page.'
               ' One extraction suggested that eq. 18 has an extra delta in its last term. The next-generation derivation and a second reading of '
               'the PDF both show eq. 18 is correct as printed. The model is calibrated to the Italian outbreak of February to April 2020, and its'
               ' parameters changed in stages as measures took effect (days 4, 12, 22, 28, 38). The default here is the day-1 set, and the later '
               'sets are not templates. The population is closed (no births or other deaths), so the infection-free states form a continuum. The '
               'report gives a control number R_c at the starting state, and the bifurcation analysis at R0 = 1 is marked not decided. The '
               "recovered compartment of an SIR model is split into H (healed) and E (dead). The paper's R is the 'recognised' (diagnosed, "
               'symptomatic) class, not recovered.'),),
    ebola_legrand=_r('adaptation',
        'Deterministic (mean-field) version of the stochastic model of Legrand, Grais, Boelle, Valleron & Flahault (2007), Epidemiology and'
        ' Infection 135(4):610-621, from its Table 2 transition rates and Table 3 values (DRC 1995)',
        'Legrand, Grais, Boelle, Valleron & Flahault (2007), Epidemiology and Infection 135(4):610-621',
        checked=True, compared=True,
        reproduced=[
            ('R0 = 2.7 for DRC 1995 and for Uganda 2000, with the printed split into community, hospital and burial terms (0.5, 0.4, 1.8 and '
             '2.6, 0.01, 0.1).'),
            ('The overall case-fatality ratio implied by the transition probabilities (81% for DRC, 53% for Uganda).'),
            ("The paper's simplified burial term d*bF/c_f agrees with the exact next-generation value to within 0.5% (DRC), and is exact only "
             'when d is the implied fatality.'),
        ],
        notes=("The paper's simulations are stochastic (Gillespie). Its appendix gives an ODE system only to derive R0. The equations here are the"
               ' mean-field system of the eight transitions in its Table 2, written for this tool. Minus signs and arrows were garbled when the '
               'text was extracted from the file, so the rates were confirmed by reproducing the printed R0 values and their three-way split, not '
               'by eye on the typeset page. The paper derives the hospital-stage rates from the community ones (c_dh = 1/(1/c_d - 1/c_h), c_ih = '
               '1/(1/c_i - 1/c_h)). Here they are separate inputs with those defaults, so keep them consistent if you change the durations. '
               'Coefficients are per week in the paper and per day here (divided by 7). Not included: the intervention in the paper (hospital and '
               'burial transmission cut to 0, community transmission reduced by a factor 1 - z from a given date, with fitted z = 12% for DRC and '
               '88% for Uganda and very wide intervals). The Uganda values for the infectious period and the hospitalised proportion were borrowed'
               ' from the DRC epidemic in the paper. The three transmission coefficients cannot be told apart from case counts alone (wide '
               "confidence intervals). The defaults are the paper's DRC point estimates. Population 200,000 and 3 index cases are the paper's DRC "
               'inputs. The index cases are placed in I.'),),
    malaria_chitnis=_r('thesis',
        'Chitnis, PhD thesis, University of Arizona (2005), eq. (2.1) and Table 2.3',
        'Chitnis, Cushing & Hyman (2006), SIAM J. Appl. Math. 67(1):24-45',
        checked=True, compared=True,
        reproduced=[
            ('The defaults equal thesis Table 2.3 exactly.'),
        ],
        notes=('This is the thesis version. The journal paper is in the library as malaria_chitnis_2006. The paper says the thesis model is the '
               'same except for the mosquito biting rate (a fixed rate per mosquito here, while in the paper the total bites depend on both '
               'populations). The thesis R0 = sqrt(Kvh*Khv) is a two-generation R0, and the engine uses the next-generation R0. The thesis prints '
               "R0 = 0.9690 for its Table 2.3, but its own definitions give 0.958 (documented in the tests). The journal paper's printed R0 = "
               '0.9898 is reproduced. Table values differ between the two sources. For example, the carrier transmission probability is 8.333e-3 '
               "in the thesis table as it was available here, and 8.333e-2 in the paper's Table 4.1."),),
    malaria_chitnis_2006=_r('peer_reviewed',
        'Chitnis, Cushing & Hyman (2006), SIAM J. Appl. Math. 67(1):24-45',
        'Chitnis, Cushing & Hyman (2006), SIAM J. Appl. Math. 67(1):24-45',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed system (2.1) with infection rates (2.3) and total bites (2.4). The printed scaled system (2.8) is consistent with it.'),
            ('R0 = sqrt(Kvh*Khv) with (3.3): R0 = 0.9898 for Table 4.1, 1.155 for sigma_v = 0.7 and sigma_h = 21, and 1.6 for psi_v = 0.13 and '
             'mu1_v = 0.033.'),
            ('R0 is linear in zeta (4.3): R0 = 1 at zeta = 7.494e-4 (delta_h = 3.454e-4) and 7.209e-4 (delta_h = 3.419e-5). Table 4.1 sits at '
             'the saddle-node zeta = 7.417e-4.'),
            ('Three equilibria at Table 4.1: a stable disease-free state, a stable large endemic state and an unstable small endemic state. '
             'Endemic states below R0 = 1 appear only for the larger disease death rate.'),
            ('Fig. 4.2: initial condition 1 approaches the endemic state, and initial condition 2 approaches the disease-free state.'),
        ],
        notes=('The original was read on 18 Nov 2026 and Table 4.1 was checked against the text. The defaults are Table 4.1 and the initial state '
               'of Fig. 4.2, initial condition 1. The horizon is 2000 days, as in that figure. The approach to the endemic state takes far longer,'
               ' with damped oscillations over tens of thousands of days. Parameter names: sigma_v and sigma_h are as in the paper, and beta_vh_r '
               "is the paper's beta-tilde. The paper's Theorems 4.1 and 4.2 (an endemic state exists for all R0 > 1, by Rabinowitz global "
               'bifurcation theory) and Theorem 4.3 (the bifurcation is supercritical when delta_h = 0, by a Lyapunov-Schmidt expansion) are the '
               "authors' own proofs and are not reproduced. The paper says the subcritical bifurcation for delta_h = 3.454e-4 is shown numerically"
               " and not proved. The tool's numerical equilibria agree. The tool's symbolic bifurcation test (Castillo-Chavez and Song) is too "
               'slow on this model, so the direction of the bifurcation is checked through the equilibria themselves. Table 4.1 raises the '
               'mosquito birth and death rates so that R0 falls below 1 (the realistic values psi_v = 0.13 and mu1_v = 0.033 give R0 = 1.6).'),),
    siqs_mass_action=_r('peer_reviewed',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed system (1) of Section 2 (SIQS, mass action).'),
            ('Rq and the disease-free point (A/d, 0, ...). Rq does not depend on epsilon and falls as delta grows.'),
            ('The endemic point of Section 2 (S*, I*, Q*, N*) is an equilibrium. The printed Lyapunov derivative of Theorem 2 equals dV/dt of '
             'the printed V along the vector field (alpha > 0). The endemic point is locally stable at random parameter sets.'),
        ],
        notes=('The original was read on 18 Nov 2026 and every formula was checked against it. The paper writes the natural death rate as d, and '
               "delta is the quarantine rate. The defaults are the paper's Section 8 values (A = d = 0.00027473 per week, which is a 70-year life,"
               ' gamma = delta = 0.1, epsilon = 0.022, no disease deaths, Rq = 2), with N = A/d = 1 so the compartments are proportions. The paper'
               " gives no initial conditions. The quarantine reproduction number Rq is the engine's next-generation R0 (one infectious class I, "
               'and Q does not infect). It does not depend on epsilon and it falls when delta grows, as the paper says. Not included: the '
               'exponential demographic version (Section 8, said to give the same Jacobian for the fractions) and the SEIQR generalisations of '
               "Feng and Thieme. The paper's global-stability proofs (Lyapunov functions with Liapunov-LaSalle, Dulac and Poincare-Bendixson "
               "arguments, and Lemma 1 on limiting systems) are the authors' own and the tool does not reproduce them. It gives local stability by"
               ' eigenvalues and Routh-Hurwitz, and only numerical (Volterra-type) evidence for global stability. The Lyapunov function of Theorem'
               " 2 divides by alpha, so the printed proof covers alpha > 0 only. The tool's own Volterra candidate is positive somewhere at the "
               "defaults (the paper's function adds squared terms in N and Q), so the tool reports global stability as unproved for this model, "
               'although the paper proves it.'),),
    siqs_standard=_r('peer_reviewed',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed system (2) of Section 3 (SIQS, standard incidence).'),
            ('Rq and the disease-free point (A/d, 0, ...). Rq does not depend on epsilon and falls as delta grows.'),
            ('The endemic point of Section 3 (S*, I*, Q*, N*) is an equilibrium and is locally stable at random parameter sets. The paper proves'
             ' global stability only for alpha = 0 and says it expects it for alpha > 0, without proof.'),
        ],
        notes=('The original was read on 18 Nov 2026 and every formula was checked against it. The paper writes the natural death rate as d, and '
               "delta is the quarantine rate. The defaults are the paper's Section 8 values (A = d = 0.00027473 per week, which is a 70-year life,"
               ' gamma = delta = 0.1, epsilon = 0.022, no disease deaths, Rq = 2), with N = A/d = 1 so the compartments are proportions. The paper'
               " gives no initial conditions. The quarantine reproduction number Rq is the engine's next-generation R0 (one infectious class I, "
               'and Q does not infect). It does not depend on epsilon and it falls when delta grows, as the paper says. Not included: the '
               'exponential demographic version (Section 8, said to give the same Jacobian for the fractions) and the SEIQR generalisations of '
               "Feng and Thieme. The paper's global-stability proofs (Lyapunov functions with Liapunov-LaSalle, Dulac and Poincare-Bendixson "
               "arguments, and Lemma 1 on limiting systems) are the authors' own and the tool does not reproduce them. It gives local stability by"
               ' eigenvalues and Routh-Hurwitz, and only numerical (Volterra-type) evidence for global stability. The symbolic endemic solve is '
               'not decided here. The endemic point is found numerically and agrees with the printed one.'),),
    siqs_adjusted=_r('peer_reviewed',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed system (5) of Section 4 (SIQS, quarantine-adjusted incidence).'),
            ('Rq and the disease-free point (A/d, 0, ...). Rq does not depend on epsilon and falls as delta grows.'),
            ('The endemic point of Section 4 (S* = I*/(Rq - 1), I*, Q*) is an equilibrium and is locally stable at random parameter sets.'),
        ],
        notes=('The original was read on 18 Nov 2026 and every formula was checked against it. The paper writes the natural death rate as d, and '
               "delta is the quarantine rate. The defaults are the paper's Section 8 values (A = d = 0.00027473 per week, which is a 70-year life,"
               ' gamma = delta = 0.1, epsilon = 0.022, no disease deaths, Rq = 2), with N = A/d = 1 so the compartments are proportions. The paper'
               " gives no initial conditions. The quarantine reproduction number Rq is the engine's next-generation R0 (one infectious class I, "
               'and Q does not infect). It does not depend on epsilon and it falls when delta grows, as the paper says. Not included: the '
               'exponential demographic version (Section 8, said to give the same Jacobian for the fractions) and the SEIQR generalisations of '
               "Feng and Thieme. The paper's global-stability proofs (Lyapunov functions with Liapunov-LaSalle, Dulac and Poincare-Bendixson "
               "arguments, and Lemma 1 on limiting systems) are the authors' own and the tool does not reproduce them. It gives local stability by"
               ' eigenvalues and Routh-Hurwitz, and only numerical (Volterra-type) evidence for global stability. The paper omits the proof of '
               'Theorem 4, saying it is analogous to Section 3.'),),
    siqr_mass_action=_r('peer_reviewed',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed system (6) of Section 5 (SIQR, mass action).'),
            ('Rq and the disease-free point (A/d, 0, ...). Rq does not depend on epsilon and falls as delta grows.'),
            ('The endemic point of Section 5 (S*, I*, Q*, R*) is an equilibrium and is locally stable at random parameter sets.'),
        ],
        notes=('The original was read on 18 Nov 2026 and every formula was checked against it. The paper writes the natural death rate as d, and '
               "delta is the quarantine rate. The defaults are the paper's Section 8 values (A = d = 0.00027473 per week, which is a 70-year life,"
               ' gamma = delta = 0.1, epsilon = 0.022, no disease deaths, Rq = 2), with N = A/d = 1 so the compartments are proportions. The paper'
               " gives no initial conditions. The quarantine reproduction number Rq is the engine's next-generation R0 (one infectious class I, "
               'and Q does not infect). It does not depend on epsilon and it falls when delta grows, as the paper says. Not included: the '
               'exponential demographic version (Section 8, said to give the same Jacobian for the fractions) and the SEIQR generalisations of '
               "Feng and Thieme. The paper's global-stability proofs (Lyapunov functions with Liapunov-LaSalle, Dulac and Poincare-Bendixson "
               "arguments, and Lemma 1 on limiting systems) are the authors' own and the tool does not reproduce them. It gives local stability by"
               ' eigenvalues and Routh-Hurwitz, and only numerical (Volterra-type) evidence for global stability. '),),
    siqr_standard=_r('peer_reviewed',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed system (7) of Section 6 (SIQR, standard incidence).'),
            ('Rq and the disease-free point (A/d, 0, ...). Rq does not depend on epsilon and falls as delta grows.'),
            ('The endemic point (9) is an equilibrium and is locally stable at random parameter sets.'),
        ],
        notes=('The original was read on 18 Nov 2026 and every formula was checked against it. The paper writes the natural death rate as d, and '
               "delta is the quarantine rate. The defaults are the paper's Section 8 values (A = d = 0.00027473 per week, which is a 70-year life,"
               ' gamma = delta = 0.1, epsilon = 0.022, no disease deaths, Rq = 2), with N = A/d = 1 so the compartments are proportions. The paper'
               " gives no initial conditions. The quarantine reproduction number Rq is the engine's next-generation R0 (one infectious class I, "
               'and Q does not infect). It does not depend on epsilon and it falls when delta grows, as the paper says. Not included: the '
               'exponential demographic version (Section 8, said to give the same Jacobian for the fractions) and the SEIQR generalisations of '
               "Feng and Thieme. The paper's global-stability proofs (Lyapunov functions with Liapunov-LaSalle, Dulac and Poincare-Bendixson "
               "arguments, and Lemma 1 on limiting systems) are the authors' own and the tool does not reproduce them. It gives local stability by"
               ' eigenvalues and Routh-Hurwitz, and only numerical (Volterra-type) evidence for global stability. The paper proves global '
               'stability only without disease deaths (alpha1 = alpha2 = 0).'),),
    siqr_adjusted=_r('peer_reviewed',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        'Hethcote, Zhien & Shengbing (2002), Mathematical Biosciences 180:141-160',
        same=True, checked=True, compared=True,
        reproduced=[
            ('The printed system (11) of Section 7 and Rq of (8). The endemic point (12) is an equilibrium.'),
            ('The printed Jacobian at the endemic point, the characteristic coefficients c1..c4 and the Hurwitz determinants H2 and H3, '
             'including the factorisation of H3 with its single negative term -delta*epsilon*C.'),
            ('The Hopf curve of Fig. 3 for delta = 2: Rq between 1.4 and 3.5 (eps = 0.4) and between 1.15 and 7.9 (eps = 0.2), with the printed '
             'periods 7.3, 2.9, 11.9 and 1.8 years at those Rq. The largest Rq on the curves is 14.6, and the curves hardly depend on gamma.'),
            ('Fig. 4: the equilibrium (0.39987, 6.5942e-5, 3.2949e-4, 0.59974), eigenvalues -0.401, -0.000275 and a complex pair with imaginary '
             'part 0.0321 and a small positive real part, period 3.8 years.'),
            ('The Section 8 examples: the scarlet-fever-like set with I* = 7.14e-5 and period 1.64 years, and the third set with I* = 6.88e-4 '
             'and period 16.5 years. A simulation shows the stable limit cycle with I between about 0.0005 and 0.001 (supercritical Hopf '
             'bifurcation).'),
            ('The endemic point is stable at Rq beyond the Hopf curve and unstable inside it.'),
        ],
        notes=('The original was read on 18 Nov 2026 and every formula was checked against it. The paper writes the natural death rate as d, and '
               "delta is the quarantine rate. The defaults are the paper's Section 8 values (A = d = 0.00027473 per week, which is a 70-year life,"
               ' gamma = delta = 0.1, epsilon = 0.022, no disease deaths, Rq = 2), with N = A/d = 1 so the compartments are proportions. The paper'
               " gives no initial conditions. The quarantine reproduction number Rq is the engine's next-generation R0 (one infectious class I, "
               'and Q does not infect). It does not depend on epsilon and it falls when delta grows, as the paper says. Not included: the '
               'exponential demographic version (Section 8, said to give the same Jacobian for the fractions) and the SEIQR generalisations of '
               'Feng and Thieme. The tool detects the unstable spiral from the eigenvalues at the endemic point and says the numbers keep '
               'changing. The defaults start close to the endemic point (I = 0.001 against I* = 0.000688). After a first epidemic from one small '
               'seed the infected fall far below one individual, and the integrators then disagree about when they return. A simulation of 3000 '
               'weeks (about 3.5 cycles) shows the cycle beginning. The settled limit cycle needs about a million weeks, because the real part of '
               "the eigenvalue is 8e-7 per week. Findings in the paper: (1) The printed N* of eq. (12) has '- delta + alpha1' in its denominator, "
               "where S*, I*, Q*, R* have '- delta - alpha1'. S* + I* + Q* + R* needs the minus. (2) The printed real part of the Fig. 4 "
               'eigenvalue pair is 6.41e-5 and the tool gets 6.55e-5. The printed value is rounded, and the pair is nearly imaginary. (3) The '
               "minimum of I on the Fig. 4 limit cycle (the paper says about 1e-45) is not reproduced, because the tool's integrators cannot "
               "follow a trajectory that far below one individual. The paper's global-stability proofs (Lyapunov functions with Liapunov-LaSalle, "
               "Dulac and Poincare-Bendixson arguments, and Lemma 1 on limiting systems) are the authors' own and the tool does not reproduce "
               'them. It gives local stability by eigenvalues and Routh-Hurwitz, and only numerical (Volterra-type) evidence for global stability.'
               ' The paper proved the Hopf bifurcation by Lemma 8 and checked it numerically (transversality, and supercriticality with LOCBIF). '
               'The tool checks the eigenvalues and does not run a Hopf bifurcation theorem.'),),
)


def record(name):
    """Evidence record for a template, with the readable name of its kind."""
    r = EVIDENCE.get(name)
    if r is None:
        return None
    return dict(r, evidence_label=KINDS[r["evidence"]])
