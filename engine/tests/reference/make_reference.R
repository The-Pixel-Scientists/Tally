# Makes the made-up data sets in tests/data/ and the numbers in
# reference.json that the engine's tests compare against. Every number here
# comes from R, so the tests check Stats Studio against a second, widely
# trusted implementation and not against itself.
#
# Run from this folder:  Rscript make_reference.R
# Needs R with: survey car psych lme4 geepack metafor pwr ordinal GPArotation
# emmeans jsonlite afex mice pROC forecast ca MatchIt effectsize rstatix
# nnet MASS survival cluster nortest (context.md in this folder says how to
# install them). The data are random numbers from a fixed seed: no real
# person or survey is in them.

suppressPackageStartupMessages({
  library(jsonlite); library(survey); library(car); library(rstatix); library(emmeans)
})
options(digits = 15, contrasts = c("contr.treatment", "contr.poly"))
set.seed(20261208)
ref <- list()
num <- function(x) unname(as.numeric(x))

# ------------------------------------------------------------------ data
n <- 600
region <- sample(1:4, n, replace = TRUE, prob = c(.3, .25, .25, .2))
gender <- sample(1:2, n, replace = TRUE)
age <- round(runif(n, 18, 80))
clinic <- sample(1:30, n, replace = TRUE)
clinic_effect <- rnorm(30, 0, 2)[clinic]
income <- round(exp(rnorm(n, 10 + 0.1 * region, 0.5)))
f1 <- rnorm(n); f2 <- 0.3 * f1 + rnorm(n)
likert <- function(z) pmin(5, pmax(1, round(3 + z)))
q1 <- likert(0.9 * f1 + rnorm(n, 0, .6)); q2 <- likert(0.8 * f1 + rnorm(n, 0, .7)); q3 <- likert(0.7 * f1 + rnorm(n, 0, .8))
q4 <- likert(0.9 * f2 + rnorm(n, 0, .6)); q5 <- likert(0.8 * f2 + rnorm(n, 0, .7)); q6 <- likert(0.7 * f2 + rnorm(n, 0, .8))
score1 <- round(50 + 2 * region + 0.1 * age + 3 * (gender == 2) + clinic_effect + rnorm(n, 0, 8), 1)
score2 <- round(score1 + 2 + 1.5 * (region == 3) + rnorm(n, 0, 5), 1)
score3 <- round(score2 + 1 + rnorm(n, 0, 7), 1)
lp <- -3 + 0.03 * age + 0.4 * (gender == 2) + 0.25 * (region == 2) + 0.04 * (score1 - 60)
satisfied <- rbinom(n, 1, plogis(lp))
latent <- 0.03 * age + 0.5 * (gender == 2) + rlogis(n)
worry <- as.integer(cut(latent, c(-Inf, 1, 2.5, Inf)))
visits <- rpois(n, exp(0.2 + 0.01 * age + 0.2 * (gender == 2)))
wt <- round(runif(n, 0.3, 3) * ifelse(region == 1, 1.5, 1), 4)
time <- round(rexp(n, 0.05 * exp(0.3 * (gender == 2) + 0.01 * (age - 50))), 2)
censor <- round(runif(n, 5, 60), 2)
event <- as.integer(time <= censor); time <- pmin(time, censor)
transport <- sample(c("Bus", "Car", "Cycle", "Walk"), n, replace = TRUE, prob = c(.2, .5, .1, .2))
d <- data.frame(id = 1:n, region, gender, age, clinic, income, q1, q2, q3, q4, q5, q6, score1, score2, score3, satisfied, worry, visits, wt, time, event, transport)
# A few gaps, as real files have.
d$score2[sample(n, 15)] <- NA; d$income[sample(n, 20)] <- NA; d$q3[sample(n, 10)] <- NA; d$age[sample(n, 8)] <- NA
dir.create("../data", showWarnings = FALSE)
write.csv(d, "../data/study.csv", row.names = FALSE, na = "")
d$regionf <- factor(d$region); d$genderf <- factor(d$gender)

# ------------------------------------------------------------------ describe
x <- d$income[!is.na(d$income)]
ref$describe <- list(
  income = list(n = length(x), mean = mean(x), sd = sd(x), se = sd(x) / sqrt(length(x)), median = median(x),
                skew = num(psych::describe(x, type = 2)$skew), kurtosis = num(psych::describe(x, type = 2)$kurtosis),
                q1 = num(quantile(x, .25, type = 6)), q3 = num(quantile(x, .75, type = 6)),
                shapiro_w = num(shapiro.test(x)$statistic), shapiro_p = shapiro.test(x)$p.value))
tab <- table(d$region, d$satisfied)
ch <- chisq.test(tab, correct = FALSE)
ref$crosstab <- list(chi2 = num(ch$statistic), df = num(ch$parameter), p = ch$p.value,
                     cramers_v = sqrt(num(ch$statistic) / (sum(tab) * (min(dim(tab)) - 1))),
                     lr = 2 * sum(tab * log(tab / ch$expected)))
t22 <- table(d$gender, d$satisfied)
ref$crosstab22 <- list(fisher_p = fisher.test(t22)$p.value, yates = num(chisq.test(t22)$statistic), yates_p = chisq.test(t22)$p.value,
                       odds_ratio = (t22[1, 1] * t22[2, 2]) / (t22[1, 2] * t22[2, 1]))
des <- svydesign(ids = ~1, weights = ~wt, data = d)
m <- svymean(~score1, des); rs <- svychisq(~region + satisfied, des)
ref$weighted <- list(mean = num(coef(m)), se = num(SE(m)), sd = sqrt(num(coef(svyvar(~score1, des)))),
                     rao_scott_F = num(rs$statistic), rao_scott_df1 = num(rs$parameter[1]), rao_scott_df2 = num(rs$parameter[2]), rao_scott_p = num(rs$p.value),
                     prop_satisfied = num(coef(svymean(~satisfied, des))), prop_se = num(SE(svymean(~satisfied, des))))

# ------------------------------------------------------------------ compare
t1 <- t.test(d$score1, mu = 60)
ref$ttest_one <- list(t = num(t1$statistic), df = num(t1$parameter), p = t1$p.value, lo = t1$conf.int[1] - 60, hi = t1$conf.int[2] - 60)
tw <- t.test(score1 ~ genderf, data = d); ts <- t.test(score1 ~ genderf, data = d, var.equal = TRUE)
lev <- leveneTest(score1 ~ genderf, data = d, center = mean)
ref$ttest_ind <- list(welch_t = num(tw$statistic), welch_df = num(tw$parameter), welch_p = tw$p.value, welch_lo = tw$conf.int[1], welch_hi = tw$conf.int[2],
                      student_t = num(ts$statistic), student_df = num(ts$parameter), student_p = ts$p.value,
                      levene_F = lev$`F value`[1], levene_p = lev$`Pr(>F)`[1],
                      d = num(effectsize::cohens_d(score1 ~ genderf, data = d)$Cohens_d), g = num(effectsize::hedges_g(score1 ~ genderf, data = d)$Hedges_g))
sw <- svyttest(score1 ~ genderf, des)
ref$ttest_ind_weighted <- list(t = num(sw$statistic), df = num(sw$parameter), p = num(sw$p.value), diff = num(sw$estimate))
tp <- t.test(d$score1, d$score2, paired = TRUE)
ref$ttest_paired <- list(t = num(tp$statistic), df = num(tp$parameter), p = tp$p.value, diff = num(tp$estimate), lo = tp$conf.int[1], hi = tp$conf.int[2])
a1 <- aov(score1 ~ regionf, data = d); s1 <- summary(a1)[[1]]
ow <- oneway.test(score1 ~ regionf, data = d); lv <- leveneTest(score1 ~ regionf, data = d, center = mean)
tk <- TukeyHSD(a1)$regionf; gh <- games_howell_test(d, score1 ~ regionf)
bonf <- pairwise.t.test(d$score1, d$regionf, p.adjust.method = "bonferroni")$p.value
ref$anova_oneway <- list(F = s1$`F value`[1], df1 = s1$Df[1], df2 = s1$Df[2], p = s1$`Pr(>F)`[1], ssb = s1$`Sum Sq`[1], ssw = s1$`Sum Sq`[2],
                         eta2 = s1$`Sum Sq`[1] / sum(s1$`Sum Sq`), omega2 = num(effectsize::omega_squared(a1, partial = FALSE)$Omega2),
                         welch_F = num(ow$statistic), welch_df2 = num(ow$parameter[2]), welch_p = ow$p.value,
                         levene_F = lv$`F value`[1], levene_p = lv$`Pr(>F)`[1],
                         tukey_diff_2_1 = -tk["2-1", "diff"], tukey_p_2_1 = tk["2-1", "p adj"], tukey_p_4_1 = tk["4-1", "p adj"], tukey_lo_4_1 = -tk["4-1", "upr"],
                         gh_p_1_2 = gh$p.adj[1], gh_p_1_4 = gh$p.adj[3], gh_lo_1_4 = -gh$conf.high[3], bonf_p_2_1 = bonf["2", "1"], bonf_p_4_1 = bonf["4", "1"])
wm <- svyglm(score1 ~ regionf, des); wt_test <- regTermTest(wm, ~regionf)
ref$anova_oneway_weighted <- list(F = num(wt_test$Ftest), df1 = num(wt_test$df), df2 = num(wt_test$ddf), p = num(wt_test$p))
dd <- d[!is.na(d$age), ]
m2 <- lm(score1 ~ regionf * genderf, data = d, contrasts = list(regionf = contr.sum, genderf = contr.sum)); A2 <- Anova(m2, type = 3)
m3 <- lm(score1 ~ regionf * genderf + age, data = dd, contrasts = list(regionf = contr.sum, genderf = contr.sum)); A3 <- Anova(m3, type = 3)
em <- as.data.frame(emmeans(m3, ~regionf)); pw <- as.data.frame(pairs(emmeans(m3, ~regionf), adjust = "bonferroni"))
ref$anova_factorial <- list(
  region_F = A2["regionf", "F value"], region_p = A2["regionf", "Pr(>F)"], region_ss = A2["regionf", "Sum Sq"],
  gender_F = A2["genderf", "F value"], gender_ss = A2["genderf", "Sum Sq"], inter_F = A2["regionf:genderf", "F value"], inter_p = A2["regionf:genderf", "Pr(>F)"],
  error_ss = A2["Residuals", "Sum Sq"], error_df = A2["Residuals", "Df"], r2 = summary(m2)$r.squared,
  region_eta = A2["regionf", "Sum Sq"] / (A2["regionf", "Sum Sq"] + A2["Residuals", "Sum Sq"]))
ref$ancova <- list(region_F = A3["regionf", "F value"], age_F = A3["age", "F value"], age_p = A3["age", "Pr(>F)"], inter_F = A3["regionf:genderf", "F value"],
                   emm_region1 = em$emmean[1], emm_region1_se = em$SE[1], emm_region4 = em$emmean[4], pair_1_2_diff = pw$estimate[1], pair_1_2_p = pw$p.value[1], pair_1_4_p = pw$p.value[3])
wide <- d[complete.cases(d[, c("score1", "score2", "score3")]), ]
idata <- data.frame(occasion = factor(1:3))
rm1 <- Anova(lm(cbind(score1, score2, score3) ~ 1, data = wide), idata = idata, idesign = ~occasion, type = 3); s <- summary(rm1, multivariate = FALSE)
ref$anova_repeated <- list(n = nrow(wide), F = s$univariate.tests["occasion", "F value"], ss = s$univariate.tests["occasion", "Sum Sq"], error_ss = s$univariate.tests["occasion", "Error SS"],
                           df1 = s$univariate.tests["occasion", "num Df"], df2 = s$univariate.tests["occasion", "den Df"], p = s$univariate.tests["occasion", "Pr(>F)"],
                           mauchly_W = s$sphericity.tests["occasion", "Test statistic"], mauchly_p = s$sphericity.tests["occasion", "p-value"],
                           gg = s$pval.adjustments["occasion", "GG eps"], gg_p = s$pval.adjustments["occasion", "Pr(>F[GG])"], hf = s$pval.adjustments["occasion", "HF eps"])
rm2 <- Anova(lm(cbind(score1, score2, score3) ~ regionf, data = wide, contrasts = list(regionf = contr.sum)), idata = idata, idesign = ~occasion, type = 3); s2 <- summary(rm2, multivariate = FALSE)
ref$anova_mixed <- list(between_F = s2$univariate.tests["regionf", "F value"], between_ss = s2$univariate.tests["regionf", "Sum Sq"], between_p = s2$univariate.tests["regionf", "Pr(>F)"],
                        time_F = s2$univariate.tests["occasion", "F value"], time_ss = s2$univariate.tests["occasion", "Sum Sq"],
                        inter_F = s2$univariate.tests["regionf:occasion", "F value"], inter_p = s2$univariate.tests["regionf:occasion", "Pr(>F)"],
                        gg = s2$pval.adjustments["occasion", "GG eps"], hf = s2$pval.adjustments["occasion", "HF eps"], mauchly_W = s2$sphericity.tests["occasion", "Test statistic"])
mv <- Anova(lm(cbind(score1, score2, score3) ~ regionf * genderf, data = wide, contrasts = list(regionf = contr.sum, genderf = contr.sum)), type = 3)
mvs <- summary(mv)$multivariate.tests
ref$manova <- list(region = lapply(c(Pillai = "Pillai", Wilks = "Wilks", Hotelling = "Hotelling-Lawley", Roy = "Roy"), function(k) {
  o <- car:::print.linearHypothesis.mlm; tests <- matrix(NA, 4, 4)
  SSPE <- mvs$regionf$SSPE; SSPH <- mvs$regionf$SSPH; eig <- Re(eigen(qr.coef(qr(SSPE), SSPH), symmetric = FALSE)$values)
  r <- switch(k, Pillai = car:::Pillai(eig, mvs$regionf$df, mvs$regionf$df.residual), Wilks = car:::Wilks(eig, mvs$regionf$df, mvs$regionf$df.residual),
              `Hotelling-Lawley` = car:::HL(eig, mvs$regionf$df, mvs$regionf$df.residual), Roy = car:::Roy(eig, mvs$regionf$df, mvs$regionf$df.residual))
  list(value = num(r[1]), F = num(r[2]), df1 = num(r[3]), df2 = num(r[4]), p = pf(num(r[2]), num(r[3]), num(r[4]), lower.tail = FALSE))
}))

# ------------------------------------------------------------------ relate
ct <- cor.test(d$score1, d$age); sp <- suppressWarnings(cor.test(d$score1, d$age, method = "spearman")); kd <- cor.test(d$score1, d$age, method = "kendall")
cw <- cov.wt(dd[, c("score1", "age")], wt = dd$wt, cor = TRUE)$cor[1, 2]
# A weight alone: the whole sample is the design, and the cases a missing
# value leaves out are a domain of it, as subset() has them (#176).
dds <- subset(des, !is.na(age))
dds2 <- update(dds, xy = score1 * age, xx = score1^2, yy = age^2)
wr <- svycontrast(svymean(~score1 + age + xy + xx + yy, dds2), quote((xy - score1 * age) / sqrt((xx - score1^2) * (yy - age^2))))
pc <- d[complete.cases(d[, c("score1", "score2", "age", "income")]), ]
r1 <- resid(lm(score1 ~ age + income, pc)); r2 <- resid(lm(score2 ~ age + income, pc)); pr <- cor(r1, r2)
ref$correlations <- list(r = num(ct$estimate), p = ct$p.value, lo = ct$conf.int[1], hi = ct$conf.int[2], n = num(ct$parameter) + 2,
                         rho = num(sp$estimate), rho_p = sp$p.value, tau = num(kd$estimate), tau_p = kd$p.value,
                         weighted_r = cw, weighted_r_se = num(SE(wr)), weighted_p = 2 * pt(-abs(num(coef(wr)) / num(SE(wr))), nrow(dd) - 2),
                         partial_r = pr, partial_df = nrow(pc) - 4, partial_p = 2 * pt(-abs(pr * sqrt((nrow(pc) - 4) / (1 - pr^2))), nrow(pc) - 4))

# ------------------------------------------------------------------ predict
co <- function(m, rows = NULL) { s <- coef(summary(m)); if (!is.null(rows)) s <- s[rows, , drop = FALSE]; list(b = num(s[, 1]), se = num(s[, 2]), stat = num(s[, 3]), p = num(s[, 4])) }
lm1 <- lm(score1 ~ regionf + age + income, data = d); sm1 <- summary(lm1)
ref$regression_linear <- c(co(lm1), list(r2 = sm1$r.squared, adj = sm1$adj.r.squared, see = sm1$sigma, F = num(sm1$fstatistic[1]), n = nobs(lm1),
                           beta_age = num(coef(lm(scale(score1) ~ regionf + scale(age) + scale(income), data = model.frame(lm1)))[["scale(age)"]]),
                           vif_age = car::vif(lm(score1 ~ age + income + score2, data = d))[["age"]], dw = num(car::durbinWatsonTest(lm1)$dw), ci_age_lo = confint(lm1)["age", 1]))
dsc <- subset(des, complete.cases(d[, c("score1", "age", "income")]))
wl <- svyglm(score1 ~ regionf + age + income, dsc)
ref$regression_linear_weighted <- co(wl)
lg <- glm(satisfied ~ genderf + regionf + age + score1, data = d, family = binomial)
ref$regression_logistic <- c(co(lg), list(deviance = deviance(lg), null = lg$null.deviance, aic = AIC(lg), n = nobs(lg),
                             nagelkerke = (1 - exp((deviance(lg) - lg$null.deviance) / nobs(lg))) / (1 - exp(-lg$null.deviance / nobs(lg))),
                             auc = num(pROC::auc(pROC::roc(lg$y, fitted(lg), quiet = TRUE))), or_age = exp(coef(lg)[["age"]]), or_age_lo = exp(coef(lg)[["age"]] - qnorm(.975) * coef(summary(lg))["age", 2])))
wlg <- svyglm(satisfied ~ genderf + age + score1, dds, family = quasibinomial)
ref$regression_logistic_weighted <- co(wlg)
po <- glm(visits ~ genderf + age, data = d, family = poisson)
ref$glm_poisson <- c(co(po), list(deviance = deviance(po), aic = AIC(po), ll = num(logLik(po))))
wpo <- svyglm(visits ~ genderf + age, dds, family = quasipoisson)
ref$glm_poisson_weighted <- co(wpo)
nb <- MASS::glm.nb(visits ~ genderf + age, data = d)
ref$glm_negbin <- c(co(nb), list(theta = nb$theta, ll = num(logLik(nb))))
ga <- glm(income ~ regionf + age, data = d, family = Gamma(link = "log"))
ref$glm_gamma <- c(co(ga), list(deviance = deviance(ga)))
pb <- glm(satisfied ~ genderf + age, data = d, family = binomial(link = "probit"))
ref$glm_probit <- co(pb)
mn <- nnet::multinom(transport ~ age + genderf, data = d, trace = FALSE, reltol = 1e-14, maxit = 2000); smn <- summary(mn)
ref$multinomial <- list(b_car_age = smn$coefficients["Car", "age"], se_car_age = smn$standard.errors["Car", "age"], b_walk_gender = smn$coefficients["Walk", "genderf2"],
                        se_walk_gender = smn$standard.errors["Walk", "genderf2"], deviance = mn$deviance, n = nrow(mn$fitted.values),
                        null_deviance = nnet::multinom(transport ~ 1, data = d[complete.cases(d[, c("transport", "age", "genderf")]), ], trace = FALSE, reltol = 1e-14, maxit = 2000)$deviance)
pl <- MASS::polr(factor(worry) ~ age + genderf, data = d, Hess = TRUE); spl <- coef(summary(pl))
ref$ordinal <- list(b_age = spl["age", 1], se_age = spl["age", 2], b_gender = spl["genderf2", 1], se_gender = spl["genderf2", 2], cut1 = spl["1|2", 1], cut1_se = spl["1|2", 2], cut2 = spl["2|3", 1], cut2_se = spl["2|3", 2], deviance = pl$deviance)
mx <- lme4::lmer(score1 ~ genderf + age + (1 | clinic), data = d); smx <- coef(summary(mx)); vc <- as.data.frame(lme4::VarCorr(mx))
ref$mixed <- list(b = num(smx[, 1]), se = num(smx[, 2]), var_clinic = vc$vcov[1], var_resid = vc$vcov[2], icc = vc$vcov[1] / sum(vc$vcov), n = nobs(mx))
# To the last digits: lmer's own stopping rule leaves the variances moving in the fourth. On age the fit is singular (a
# correlation of -1); lift has an effect of score2 that does vary between the clinics.
exact <- lme4::lmerControl(optimizer = "bobyqa", optCtrl = list(rhobeg = 0.02, rhoend = 1e-10, maxfun = 1e5), check.conv.singular = "ignore", calc.derivs = FALSE)
varying <- function(m) { v <- as.data.frame(lme4::VarCorr(m)); list(b = num(lme4::fixef(m)), se = num(sqrt(diag(as.matrix(vcov(m))))), var = num(v$vcov[c(1, 2, 4)]), corr = num(v$sdcor[3]), ll = num(logLik(m))) }
dm <- d; dm$lift <- dm$score1 + 3 * cos(dm$clinic) + sin(dm$clinic) * dm$score2 / 5
ref$mixed_slope <- varying(lme4::lmer(score1 ~ genderf + age + (1 + age | clinic), data = dm, control = exact))
ref$mixed_slope_ml <- varying(lme4::lmer(score1 ~ genderf + age + (1 + age | clinic), data = dm, REML = FALSE, control = exact))
ref$mixed_lift <- varying(lme4::lmer(lift ~ score2 + (1 + score2 | clinic), data = dm, control = exact))
dg <- d[complete.cases(d[, c("score1", "age", "clinic")]), ]; dg <- dg[order(dg$clinic), ]
g1 <- geepack::geeglm(score1 ~ genderf + age, id = clinic, data = dg, corstr = "independence"); sg1 <- coef(summary(g1))
g2 <- geepack::geeglm(satisfied ~ genderf + age, id = clinic, data = dg, family = binomial, corstr = "exchangeable"); sg2 <- coef(summary(g2))
ref$gee <- list(b = num(sg1[, 1]), se = num(sg1[, 2]), logit_b = num(sg2[, 1]), logit_se = num(sg2[, 2]), alpha = num(g2$geese$alpha))
med <- d[complete.cases(d[, c("age", "score1", "score2")]), ]
ma <- lm(score1 ~ age, med); mb <- lm(score2 ~ age + score1, med); mc <- lm(score2 ~ age, med)
a <- coef(ma)[["age"]]; b <- coef(mb)[["score1"]]; sa <- coef(summary(ma))["age", 2]; sb <- coef(summary(mb))["score1", 2]
ref$mediation <- list(a = a, b = b, c = coef(mc)[["age"]], direct = coef(mb)[["age"]], indirect = a * b, sobel_z = a * b / sqrt(a^2 * sb^2 + b^2 * sa^2), n = nrow(med))
mo <- d[complete.cases(d[, c("age", "score1", "score3")]), ]; mo$xc <- mo$age - mean(mo$age); mo$wc <- mo$score1 - mean(mo$score1)
mm <- lm(score3 ~ xc * wc, mo); et <- as.data.frame(emtrends(mm, ~wc, var = "xc", at = list(wc = c(-sd(mo$score1), 0, sd(mo$score1)))))
ref$moderation <- c(co(mm), list(slope_low = et$xc.trend[1], slope_low_se = et$SE[1], slope_high = et$xc.trend[3], r2 = summary(mm)$r.squared))

# ------------------------------------------------------------------ non-parametric
gt <- table(d$transport); g1 <- chisq.test(gt); g2 <- chisq.test(gt, p = c(.2, .5, .1, .2))
bt <- binom.test(sum(d$satisfied == 0), n, p = 0.6)
x <- d$score1; med <- median(x); ab <- x >= med; n1 <- sum(ab); n2 <- sum(!ab); runs <- 1 + sum(ab[-1] != ab[-n])
rmu <- 2 * n1 * n2 / (n1 + n2) + 1; rvar <- 2 * n1 * n2 * (2 * n1 * n2 - n1 - n2) / ((n1 + n2)^2 * (n1 + n2 - 1))
li <- nortest::lillie.test(d$score1); shp <- shapiro.test(d$score1)
mw <- wilcox.test(score1 ~ genderf, data = d, exact = FALSE, correct = TRUE)
kw <- kruskal.test(score1 ~ regionf, data = d); dn <- dunn_test(d, score1 ~ regionf, p.adjust.method = "bonferroni")
wx <- wilcox.test(d$score2, d$score1, paired = TRUE, exact = FALSE, correct = FALSE)
fr <- friedman.test(as.matrix(wide[, c("score1", "score2", "score3")]))
bin <- data.frame(a = as.integer(d$q1 >= 4), b = as.integer(d$q2 >= 4), c = as.integer(d$q4 >= 3)); k <- 3
cs <- colSums(bin); rs2 <- rowSums(bin); cq <- (k - 1) * (k * sum(cs^2) - sum(cs)^2) / (k * sum(rs2) - sum(rs2^2))
write.csv(cbind(d[, c("id", "region")], bin), "../data/binary.csv", row.names = FALSE)
mc <- mcnemar.test(table(bin$a, bin$b)); mt <- chisq.test(table(d$score1 > median(d$score1), d$region), correct = FALSE)
ref$nonparametric <- list(gof = num(g1$statistic), gof_p = g1$p.value, gof2 = num(g2$statistic), gof2_p = g2$p.value, binom_p = bt$p.value, binom_lo = bt$conf.int[1], binom_hi = bt$conf.int[2],
  runs = runs, runs_z = (runs - rmu) / sqrt(rvar), lillie_D = num(li$statistic), shapiro_W = num(shp$statistic), shapiro_p = shp$p.value,
  mw_W = num(mw$statistic), mw_p = mw$p.value, kw_H = num(kw$statistic), kw_p = kw$p.value, dunn_z_1_2 = dn$statistic[1], dunn_p_1_2 = dn$p[1], dunn_padj_1_4 = dn$p.adj[3],
  wilcoxon_V = num(wx$statistic), wilcoxon_p = wx$p.value, friedman = num(fr$statistic), friedman_p = fr$p.value, cochran_q = cq, cochran_p = pchisq(cq, k - 1, lower.tail = FALSE),
  mcnemar = num(mc$statistic), mcnemar_p = mc$p.value, median_chi = num(mt$statistic), median_p = mt$p.value)

# ------------------------------------------------------------------ scales
items <- na.omit(d[, c("q1", "q2", "q3", "q4", "q5", "q6")])
al <- suppressWarnings(psych::alpha(items[, 1:3])); R6 <- cor(items)
kmo <- psych::KMO(R6); bart <- psych::cortest.bartlett(R6, n = nrow(items))
# R's own varimax() and psych's default stop well short of the best rotation (they watch the criterion, which is
# flat near its peak), so the loadings are rotated here by GPArotation run to a tight tolerance.
vmax <- function(L) suppressWarnings(unclass(GPArotation::Varimax(L, normalize = TRUE, eps = 1e-10, maxit = 20000)$loadings))
pc0 <- psych::principal(items, nfactors = 2, rotate = "none"); pa0 <- psych::fa(items, nfactors = 2, fm = "pa", rotate = "none", max.iter = 1000, min.err = 1e-10, SMC = TRUE)
pc <- list(loadings = vmax(unclass(pc0$loadings)[, 1:2]), communality = pc0$communality); pa <- list(loadings = vmax(unclass(pa0$loadings)[, 1:2]), communality = pa0$communality)
# With Kaiser's normalisation, as SPSS and Tally have it; each factor is turned so that its loadings add up to more than nothing.
ob <- GPArotation::oblimin(unclass(pc0$loadings)[, 1:2], normalize = TRUE, eps = 1e-10, maxit = 20000); up <- sign(colSums(ob$loadings))
ref$scale <- list(n = nrow(items), alpha = al$total$raw_alpha, std_alpha = al$total$std.alpha, r_drop = num(al$item.stats$r.drop), alpha_drop = num(al$alpha.drop$raw_alpha),
  kmo = kmo$MSA, bartlett = bart$chisq, bartlett_df = bart$df, eigen = num(eigen(R6)$values),
  pca_loadings = abs(unclass(pc$loadings)[, 1:2]), pca_h2 = num(pc$communality), pca_ss = sort(num(colSums(unclass(pc$loadings)^2)), decreasing = TRUE),
  paf_h2 = num(pa$communality), paf_loadings = abs(unclass(pa$loadings)[, 1:2]), oblimin_phi = ob$Phi[1, 2] * up[1] * up[2], oblimin_loadings = unclass(ob$loadings) %*% diag(up))
cat <- ca::ca(table(d$region, d$transport))
ref$correspondence <- list(sv = num(cat$sv), row1 = abs(num(cat$rowcoord[, 1] * cat$sv[1])), col1 = abs(num(cat$colcoord[, 1] * cat$sv[1])), mass = num(cat$rowmass))

# ------------------------------------------------------------------ classify
cl <- na.omit(d[, c("score1", "score2", "score3", "age", "region", "satisfied")])
ld <- MASS::lda(factor(region) ~ score1 + score2 + age, data = cl); mvw <- summary(manova(cbind(score1, score2, age) ~ factor(region), data = cl), test = "Wilks")
pr <- pROC::roc(d$satisfied, d$score1, quiet = TRUE, direction = "<"); hc <- hclust(dist(scale(cl[1:200, c("score1", "score2", "age")])), method = "ward.D2")
km <- kmeans(scale(cl[, c("score1", "score2", "age")]), centers = 3, nstart = 50, iter.max = 100)
ref$classify <- list(n = nrow(cl), lda_svd = num(ld$svd), lda_scaling1 = abs(num(ld$scaling[, 1])), wilks = mvw$stats[1, "Wilks"], lda_acc = mean(predict(ld)$class == cl$region),
  lda_cv = mean(MASS::lda(factor(region) ~ score1 + score2 + age, data = cl, CV = TRUE)$class == cl$region),
  auc = num(pROC::auc(pr)), auc_se = sqrt(pROC::var(pr)), hclust_sizes = sort(num(table(cutree(hc, 3))), decreasing = TRUE), hclust_top = rev(hc$height)[1:3],
  kmeans_within = km$tot.withinss, kmeans_sizes = sort(num(km$size), decreasing = TRUE))

# ------------------------------------------------------------------ survival
suppressPackageStartupMessages(library(survival))
sf <- survfit(Surv(time, event) ~ 1, data = d, conf.type = "log-log"); ssf <- summary(sf)$table; sfg <- survfit(Surv(time, event) ~ gender, data = d, conf.type = "log-log")
sd1 <- survdiff(Surv(time, event) ~ gender, data = d); sd4 <- survdiff(Surv(time, event) ~ region, data = d)
cx <- coxph(Surv(time, event) ~ genderf + age, data = d); scx <- summary(cx); at10 <- summary(sf, times = 10)
ref$survival <- list(n = sf$n, events = sum(d$event), median = num(ssf["median"]), median_lo = num(ssf["0.95LCL"]), median_hi = num(ssf["0.95UCL"]), rmean = num(ssf["rmean"]),
  s10 = at10$surv, s10_lo = at10$lower, s10_hi = at10$upper, median_g1 = num(summary(sfg)$table[1, "median"]), median_g2 = num(summary(sfg)$table[2, "median"]),
  logrank = sd1$chisq, logrank_p = 1 - pchisq(sd1$chisq, 1), logrank4 = sd4$chisq, cox_b = num(coef(cx)), cox_se = num(scx$coefficients[, "se(coef)"]), cox_hr = num(scx$conf.int[, 1]),
  cox_lr = 2 * (cx$loglik[2] - cx$loglik[1]), cox_wald = cx$wald.test, cox_concordance = num(scx$concordance[1]), cox_n = cx$n)

# ------------------------------------------------------------------ time series
set.seed(77); tt <- 1:144
ar <- as.numeric(arima.sim(list(ar = 0.6), n = 144, sd = 3))
sales <- round(200 + 0.8 * tt + 15 * sin(2 * pi * tt / 12) + 8 * cos(2 * pi * tt / 6) + ar, 2)
month <- format(seq(as.Date("2014-01-01"), by = "month", length.out = 144), "%Y-%m-%d")
write.csv(data.frame(month, sales, visitors = round(1000 + cumsum(rnorm(144, 2, 20)))), "../data/series.csv", row.names = FALSE)
ts1 <- ts(sales, frequency = 12); ac <- acf(sales, lag.max = 12, plot = FALSE)$acf[-1]; pac <- pacf(sales, lag.max = 12, plot = FALSE)$acf
lb <- Box.test(sales, lag = 12, type = "Ljung-Box"); dec <- decompose(ts1); decm <- decompose(ts1, type = "multiplicative")
dsales <- diff(sales); a1 <- arima(dsales, order = c(1, 0, 1), method = "ML"); a2 <- arima(sales, order = c(1, 1, 1), method = "ML"); fc <- predict(a2, n.ahead = 6)
a3 <- arima(ts1, order = c(1, 0, 0), seasonal = list(order = c(0, 1, 1), period = 12), method = "ML")
ref$series <- list(acf = num(ac), pacf = num(pac), ljung = num(lb$statistic), ljung_p = lb$p.value, seasonal = num(dec$figure), seasonal_mult = num(decm$figure), trend_first = num(na.omit(dec$trend))[1],
  arma_coef = num(coef(a1)), arma_ll = a1$loglik, arima_coef = num(coef(a2)), arima_se = num(sqrt(diag(a2$var.coef))), arima_ll = a2$loglik, arima_aic = AIC(a2), arima_fc = num(fc$pred), arima_fc_se = num(fc$se),
  sarima_coef = num(coef(a3)), sarima_ll = a3$loglik)

# ------------------------------------------------------------------ missing data
mcar <- d[, c("score1", "score2", "income")]; mcar$income <- mcar$income / 1000
negll <- function(th) {       # the observed-data log likelihood, maximised directly (not by EM)
  mu <- th[1:3]; L <- matrix(0, 3, 3); L[lower.tri(L, diag = TRUE)] <- th[4:9]; diag(L) <- exp(diag(L)); S <- L %*% t(L); ll <- 0
  for (i in seq_len(nrow(mcar))) { o <- !is.na(mcar[i, ]); x <- as.numeric(mcar[i, o]); So <- S[o, o, drop = FALSE]
    ll <- ll - 0.5 * (log(det(So)) + t(x - mu[o]) %*% solve(So) %*% (x - mu[o])) }
  -as.numeric(ll) }
cc <- na.omit(mcar); L0 <- t(chol(cov(cc))); st <- c(colMeans(cc), log(L0[1, 1]), L0[2, 1], L0[3, 1], log(L0[2, 2]), L0[3, 2], log(L0[3, 3]))
op <- optim(st, negll, method = "BFGS", control = list(reltol = 1e-14, maxit = 2000)); op <- optim(op$par, negll, method = "BFGS", control = list(reltol = 1e-15, maxit = 2000))
mu <- op$par[1:3]; L <- matrix(0, 3, 3); L[lower.tri(L, diag = TRUE)] <- op$par[4:9]; diag(L) <- exp(diag(L)); S <- L %*% t(L)
pat <- apply(is.na(mcar), 1, function(r) paste(as.integer(r), collapse = "")); d2 <- 0; dfm <- -3
for (pp in unique(pat)) { rows <- mcar[pat == pp, , drop = FALSE]; o <- !is.na(rows[1, ]); diff <- colMeans(rows[, o, drop = FALSE]) - mu[o]
  d2 <- d2 + nrow(rows) * as.numeric(t(diff) %*% solve(S[o, o, drop = FALSE]) %*% diff); dfm <- dfm + sum(o) }
write.csv(mcar, "../data/gaps.csv", row.names = FALSE, na = "")
ps <- mice::pool.scalar(c(10.1, 10.4, 9.8, 10.6, 10.0), c(0.25, 0.27, 0.24, 0.26, 0.25), n = 100, k = 1)
ref$missing <- list(em_mu = mu, em_sigma = S, little_chi = d2, little_df = dfm, patterns = length(unique(pat)), pool_est = ps$qbar, pool_t = ps$t, pool_df = ps$df, pool_b = ps$b, pool_fmi = ps$fmi)

# ------------------------------------------------------------------ plan
library(pwr); library(metafor)
ref$power <- list(t_n = pwr.t.test(d = 0.5, power = 0.8)$n, t_power = pwr.t.test(d = 0.3, n = 60)$power, t_d = pwr.t.test(n = 40, power = 0.9)$d, t2n = pwr.t2n.test(n1 = 30, n2 = 60, d = 0.5)$power,
  paired_n = pwr.t.test(d = 0.4, power = 0.8, type = "paired")$n, anova_n = pwr.anova.test(k = 4, f = 0.25, power = 0.8)$n, anova_power = pwr.anova.test(k = 3, f = 0.2, n = 40)$power,
  r_n = pwr.r.test(r = 0.3, power = 0.8)$n, r_power = pwr.r.test(r = 0.2, n = 100)$power, p_n = pwr.2p.test(h = ES.h(0.6, 0.45), power = 0.8)$n, p_power = pwr.2p.test(h = 0.3, n = 80)$power,
  chi_n = pwr.chisq.test(w = 0.3, df = 3, power = 0.8)$N, chi_power = pwr.chisq.test(w = 0.2, df = 2, N = 150)$power)
set.seed(5); kst <- 14; sei <- round(runif(kst, 0.08, 0.35), 4); yi <- round(rnorm(kst, 0.3, 0.15) + rnorm(kst, 0, sei), 4)
write.csv(data.frame(study = paste("Study", LETTERS[1:kst]), yi, sei), "../data/studies.csv", row.names = FALSE)
m_re <- rma(yi, sei = sei, method = "REML", control = list(threshold = 1e-12, maxiter = 1000)); m_dl <- rma(yi, sei = sei, method = "DL"); m_fe <- rma(yi, sei = sei, method = "FE"); pi <- predict(m_re); eg <- regtest(m_re, model = "lm")
ref$meta <- list(reml = list(est = num(m_re$beta), se = m_re$se, tau2 = m_re$tau2, I2 = m_re$I2, H2 = m_re$H2, Q = m_re$QE, Qp = m_re$QEp, lo = m_re$ci.lb, pi_lo = pi$pi.lb, pi_hi = pi$pi.ub, weights = num(weights(m_re))),
  dl = list(est = num(m_dl$beta), se = m_dl$se, tau2 = m_dl$tau2, I2 = m_dl$I2), fixed = list(est = num(m_fe$beta), se = m_fe$se, p = m_fe$pval), egger_t = num(eg$zval), egger_p = eg$pval)
mi <- na.omit(d[, c("satisfied", "age", "score1", "gender", "score3")])
mm <- MatchIt::matchit(satisfied ~ gender + age + score1, data = mi, method = "nearest", distance = "glm", caliper = 0.2, m.order = "largest"); md <- MatchIt::match.data(mm)
bal <- summary(mm)
ref$propensity <- list(n_matched = sum(mm$weights[mi$satisfied == 1] > 0), smd_age_before = bal$sum.all["age", "Std. Mean Diff."], smd_age_after = bal$sum.matched["age", "Std. Mean Diff."],
  smd_score_after = bal$sum.matched["score1", "Std. Mean Diff."], ps_mean_treated = mean(mm$distance[mi$satisfied == 1]), outcome_diff = mean(md$score3[md$satisfied == 1]) - mean(md$score3[md$satisfied == 0]))

# ------------------------------------------------------------------ a predictor in large units
# An income in the tens of thousands beside an age: an optimiser that is not told of the difference stops short.
# R's do too, so R is given the income in thousands and its answer is put back in ones.
big <- function(m) { s <- coef(summary(m)); by <- c(1, 1000); v <- c("age", "thousands")
  list(b = num(s[v, 1]) / by, se = num(s[v, if ("se(coef)" %in% colnames(s)) "se(coef)" else 2]) / by) }
le <- d[!is.na(d$income) & !is.na(d$age), ]; le$thousands <- le$income / 1000
le$q1f <- factor(le$q1); nb1 <- MASS::glm.nb(visits ~ age + thousands, data = le, control = glm.control(epsilon = 1e-12, maxit = 100))
lm1 <- lm(score1 ~ age + income + genderf, data = d); at <- round(seq(1, nobs(lm1), length.out = 9))
ref$large_units <- list(cox = big(coxph(Surv(time, event) ~ age + thousands, data = le)),
  ordinal = big(ordinal::clm(q1f ~ age + thousands, data = le)),
  negbin = c(big(nb1), list(ll = num(logLik(nb1)))),
  lowess = list(x = num(lowess(fitted(lm1), resid(lm1))$x[at]), resid = num(lowess(fitted(lm1), resid(lm1))$y[at]), scale = num(lowess(fitted(lm1), sqrt(abs(rstandard(lm1))))$y[at])))

write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "reference.json")
cat("wrote reference.json with", length(ref), "sections\n")
