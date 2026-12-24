# Makes design_reference.json: the figures R gives for the ways of handling
# weighted data that make_reference.R does not cover. Strata and clusters,
# a domain of the sample, clustered standard errors, fixed effects, and
# weighted multinomial and ordinal models. The tests in ../test_design.py
# compare Stats Studio with these.
#
# It reads ../data/study.csv (written by make_reference.R) and changes no
# data, so run it whenever a design analysis is added:
#     Rscript make_design_reference.R
# Needs R with: survey sandwich lmtest VGAM MASS ordinal jsonlite.

suppressPackageStartupMessages({
  library(jsonlite); library(survey); library(sandwich); library(lmtest)
})
# A stratum with one cluster is measured about nought, as Stats Studio does
# (engine/survey.py says why). R's own default is to stop.
options(digits = 15, contrasts = c("contr.treatment", "contr.poly"), survey.lonely.psu = "adjust")
ref <- list()
num <- function(x) unname(as.numeric(x))
co <- function(m, rows = NULL) { s <- coef(summary(m)); if (!is.null(rows)) s <- s[rows, , drop = FALSE]; list(b = num(s[, 1]), se = num(s[, 2]), stat = num(s[, 3]), p = num(s[, 4])) }

d <- read.csv("../data/study.csv")
d$regionf <- factor(d$region); d$genderf <- factor(d$gender); d$worryf <- factor(d$worry)
d$diff <- d$score1 - d$score2

# ------------------------------------------------------------------ strata and clusters
# Clinics are numbered 1 to 30 in every region, so a clinic is a cluster
# within its region: nest = TRUE.
des <- svydesign(ids = ~clinic, strata = ~region, weights = ~wt, data = d, nest = TRUE)
ci <- function(m, design) { k <- confint(m, df = degf(design)); list(lo = num(k[1]), hi = num(k[2])) }

m <- svymean(~score1, des)
ref$mean <- c(list(mean = num(coef(m)), se = num(SE(m)), sd = sqrt(num(coef(svyvar(~score1, des)))), df = degf(des), n = nrow(d)), ci(m, des))

# Cases left out by a missing value or a filter are still part of the sample: a domain.
has_income <- subset(des, !is.na(income)); mi <- svymean(~income, has_income)
ref$mean_missing <- c(list(mean = num(coef(mi)), se = num(SE(mi)), df = degf(has_income), n = nrow(has_income$variables)), ci(mi, has_income))
older <- subset(des, !is.na(age) & age >= 30); mo <- svymean(~score1, older)
ref$mean_filter <- c(list(mean = num(coef(mo)), se = num(SE(mo)), df = degf(older), n = nrow(older$variables)), ci(mo, older))
women <- subset(des, gender == 1); mw <- svymean(~score1, women)
ref$mean_split <- list(mean = num(coef(mw)), se = num(SE(mw)), df = degf(women), n = nrow(women$variables))
by <- svyby(~score1, ~gender, des, svymean)
ref$mean_by_gender <- list(mean = num(by$score1), se = num(by$se))

# A weight alone is the same: each case its own cluster in one stratum, and
# the cases a missing value, a filter, a split or a group leaves out are a
# domain of the whole sample, as subset() has them (#176).
wo <- svydesign(ids = ~1, weights = ~wt, data = d)
domain <- function(design, formula) { m <- svymean(formula, design); c(list(mean = num(coef(m)), se = num(SE(m)), df = degf(design), n = nrow(design$variables)), ci(m, design)) }
ref$weighted_missing <- domain(subset(wo, !is.na(income)), ~income)
ref$weighted_filter <- domain(subset(wo, !is.na(age) & age >= 30), ~score1)
ref$weighted_split <- domain(subset(wo, gender == 1), ~score1)
wby <- svyby(~score1, ~gender, wo, svymean)
ref$weighted_by_gender <- list(mean = num(wby$score1), se = num(wby$se))

# Percentages: the interval on the logit scale, and Rao and Scott's test of a two-way table.
pr <- svyciprop(~I(satisfied == 1), des, method = "logit", df = degf(des))
ref$proportion <- list(p = num(pr), se = num(SE(pr)), lo = num(attr(pr, "ci")[1]), hi = num(attr(pr, "ci")[2]))
rs <- svychisq(~gender + satisfied, des); rs2 <- svychisq(~worry + gender, des)
ref$rao_scott <- list(F = num(rs$statistic), df1 = num(rs$parameter[1]), df2 = num(rs$parameter[2]), p = num(rs$p.value))
ref$rao_scott_3x2 <- list(F = num(rs2$statistic), df1 = num(rs2$parameter[1]), df2 = num(rs2$parameter[2]), p = num(rs2$p.value))

# t-tests.
t1 <- (num(coef(m)) - 60) / num(SE(m))
ref$ttest_one <- list(t = t1, df = degf(des), p = 2 * pt(-abs(t1), degf(des)))
tt <- svyttest(score1 ~ genderf, des)
ref$ttest_independent <- list(t = num(tt$statistic), df = num(tt$parameter), p = num(tt$p.value), diff = num(tt$estimate))
both <- subset(des, !is.na(diff)); md <- svymean(~diff, both); tp <- num(coef(md)) / num(SE(md))
ref$ttest_paired <- list(diff = num(coef(md)), se = num(SE(md)), t = tp, df = degf(both), p = 2 * pt(-abs(tp), degf(both)))

# Analysis of variance: a Wald test of each term of the weighted model.
term <- function(model, f) { k <- regTermTest(model, f); list(F = num(k$Ftest), df1 = num(k$df), df2 = num(k$ddf), p = num(k$p)) }
ref$anova_oneway <- term(svyglm(score1 ~ worryf, des), ~worryf)
fac <- svyglm(score1 ~ genderf * worryf, des, contrasts = list(genderf = contr.sum, worryf = contr.sum))
ref$anova_factorial <- list(gender = term(fac, ~genderf), worry = term(fac, ~worryf), interaction = term(fac, ~genderf:worryf))

# A correlation, by the delta method on the weighted moments.
aged <- update(subset(des, !is.na(age)), xy = score1 * age, xx = score1^2, yy = age^2)
wr <- svycontrast(svymean(~score1 + age + xy + xx + yy, aged), quote((xy - score1 * age) / sqrt((xx - score1^2) * (yy - age^2))))
ref$correlation <- list(r = num(coef(wr)), se = num(SE(wr)), df = degf(aged) - 1, p = 2 * pt(-abs(num(coef(wr)) / num(SE(wr))), degf(aged) - 1))

# Regressions. svyglm leaves cases with a missing value out as a domain.
lin <- svyglm(score1 ~ genderf + age + income, des)
ref$regression_linear <- c(co(lin), list(df = lin$df.residual), overall = list(term(lin, ~genderf + age + income)))
ref$regression_logistic <- c(co(svyglm(satisfied ~ genderf + age + score1, des, family = quasibinomial)))
ref$glm_poisson <- co(svyglm(visits ~ genderf + age, des, family = quasipoisson))
ref$glm_gamma <- co(svyglm(income ~ genderf + age, des, family = Gamma(link = "log")))
ref$moderation <- co(svyglm(score1 ~ age * income, des), "age:income")

# Strata alone, clusters alone, and a stratum left with a single cluster
# (clinic 7 of region 1 is made a stratum of its own).
s_only <- svydesign(ids = ~1, strata = ~region, weights = ~wt, data = d)
c_only <- svydesign(ids = ~clinic, weights = ~wt, data = d)
ref$strata_only <- c(list(se = num(SE(svymean(~score1, s_only))), df = degf(s_only)), regression = list(co(svyglm(score1 ~ genderf + age, s_only))))
ref$clusters_only <- c(list(se = num(SE(svymean(~score1, c_only))), df = degf(c_only)), regression = list(co(svyglm(score1 ~ genderf + age, c_only))))
d$stratum2 <- ifelse(d$region == 1 & d$clinic == 7, 9, d$region)
lone <- svydesign(ids = ~clinic, strata = ~stratum2, weights = ~wt, data = d, nest = TRUE)
ref$lonely <- c(list(se = num(SE(svymean(~score1, lone))), df = degf(lone)), regression = list(co(svyglm(score1 ~ genderf + age, lone))))

# ------------------------------------------------------------------ clustered standard errors (no weight)
# "CR1": sandwich::vcovCL(type = "HC1"), which is Stata's vce(cluster). A
# linear model's tests use clusters - 1 degrees of freedom, as Stata's do.
dl <- d[complete.cases(d[, c("score1", "age", "income")]), ]
G <- length(unique(dl$clinic))
cl <- function(m, df = Inf, rows = NULL) {
  k <- coeftest(m, vcov. = vcovCL(m, cluster = ~clinic, type = "HC1"), df = df)
  if (!is.null(rows)) k <- k[rows, , drop = FALSE]
  list(b = num(k[, 1]), se = num(k[, 2]), stat = num(k[, 3]), p = num(k[, 4]))
}
wald <- function(m, rows, df2) {
  V <- vcovCL(m, cluster = ~clinic, type = "HC1")[rows, rows]; b <- coef(m)[rows]; q <- length(rows)
  chi <- num(t(b) %*% solve(V) %*% b)
  list(F = chi / q, chi = chi, df1 = q, df2 = df2, p_F = pf(chi / q, q, df2, lower.tail = FALSE), p_chi = pchisq(chi, q, lower.tail = FALSE))
}
m_lin <- lm(score1 ~ genderf + age + income, dl)
ref$cluster_linear <- c(cl(m_lin, G - 1), list(clusters = G, overall = wald(m_lin, 2:4, G - 1)))
m_log <- glm(satisfied ~ genderf + age + score1, binomial, d[!is.na(d$age), ])
ref$cluster_logistic <- c(cl(m_log), list(overall = wald(m_log, 2:4, Inf)))
ref$cluster_poisson <- cl(glm(visits ~ genderf + age, poisson, d[!is.na(d$age), ]))
ref$cluster_gamma <- cl(glm(income ~ genderf + age, Gamma(link = "log"), d[!is.na(d$age) & !is.na(d$income), ]), G - 1)

# ------------------------------------------------------------------ robust standard errors
# HC3, for a model whose errors are more spread in some cases than others (a
# model of countries, one row each). Tests use the residual degrees of freedom.
hc3 <- function(m) {
  V <- vcovHC(m, type = "HC3"); k <- coeftest(m, vcov. = V); rows <- 2:length(coef(m)); b <- coef(m)[rows]; q <- length(rows)
  chi <- num(t(b) %*% solve(V[rows, rows]) %*% b)
  list(b = num(k[, 1]), se = num(k[, 2]), stat = num(k[, 3]), p = num(k[, 4]),
       overall = list(F = chi / q, df1 = q, df2 = df.residual(m), p_F = pf(chi / q, q, df.residual(m), lower.tail = FALSE)))
}
ref$hc3_linear <- hc3(m_lin)

# ------------------------------------------------------------------ two shares compared
# The two-proportion z-test many survey reports use: each group counts
# for its effective sample size, (sum of weights)^2 / sum of squared weights.
# Without a weight it is prop.test(correct = FALSE), whose chi-square is z squared.
house <- function(y, g, w, first, second) {
  ok <- !is.na(y) & !is.na(g) & !is.na(w); y <- y[ok]; g <- g[ok]; w <- w[ok]
  share <- function(k) sum(w[g == k & y == 1]) / sum(w[g == k])
  size <- function(k) sum(w[g == k])^2 / sum(w[g == k]^2)
  p1 <- share(first); p2 <- share(second); n1 <- size(first); n2 <- size(second)
  pooled <- (p1 * n1 + p2 * n2) / (n1 + n2)
  z <- (p1 - p2) / sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
  list(p1 = p1, p2 = p2, n1 = n1, n2 = n2, z = z, p = 2 * pnorm(-abs(z)))
}
ref$house_weighted <- house(d$satisfied, d$gender, d$wt, 1, 2)
ref$house_weighted_regions <- house(d$satisfied, d$region, d$wt, 2, 4)
ref$house_plain <- house(d$satisfied, d$gender, rep(1, nrow(d)), 1, 2)
pt <- prop.test(table(d$gender, d$satisfied)[, 2:1], correct = FALSE)
ref$house_plain$prop_test <- list(chi = num(pt$statistic), p = pt$p.value)
# Letters under a column's percentage name the columns it is higher than. The
# p of every pair, by R's own pairwise tests without a weight (two proportions,
# and Welch's t for means), and by the test above with one. Lower triangles,
# group 2 against 1, 3 against 1 and so on, before any adjustment and after
# Bonferroni's: the share answering 4 to q1 by answer to q2, and score1 by region.
lower <- function(m) unname(m[lower.tri(m, diag = TRUE)])
yes <- table(d$q2, d$q1 == 4)[, 2:1]
quiet <- suppressWarnings
ref$letters <- list(
  share = num(yes[, 1] / rowSums(yes)),
  plain = lower(quiet(pairwise.prop.test(yes, correct = FALSE, p.adjust.method = "none"))$p.value),
  bonferroni = lower(quiet(pairwise.prop.test(yes, correct = FALSE, p.adjust.method = "bonferroni"))$p.value),
  weighted = unlist(lapply(1:4, function(a) lapply((a + 1):5, function(b) house(as.numeric(d$q1 == 4), d$q2, d$wt, b, a)$p))),
  means = num(tapply(d$score1, d$region, mean)),
  welch = lower(pairwise.t.test(d$score1, d$region, pool.sd = FALSE, p.adjust.method = "none")$p.value),
  welch_bonferroni = lower(pairwise.t.test(d$score1, d$region, pool.sd = FALSE, p.adjust.method = "bonferroni")$p.value))

# ------------------------------------------------------------------ fixed effects
# A dummy for every group, the plain way. Stats Studio takes the groups out
# without building the dummies (linear models), so the two are held together here.
rows <- 2:4
pick <- function(m) { s <- coef(summary(m))[rows, , drop = FALSE]; list(b = num(s[, 1]), se = num(s[, 2]), stat = num(s[, 3]), p = num(s[, 4])) }
fe <- lm(score1 ~ genderf + age + income + factor(clinic), dl)
only_groups <- lm(score1 ~ factor(clinic), dl)
ref$fixed_linear <- c(pick(fe), list(df = fe$df.residual, r2 = summary(fe)$r.squared, within = 1 - deviance(fe) / deviance(only_groups), n = nobs(fe)))
ref$fixed_linear_cluster <- cl(fe, G - 1, rows)
# Two fixed effects that cross (clinic and region), and two where one sits inside the other.
fe2 <- lm(score1 ~ age + income + factor(clinic) + factor(region), dl)
ref$fixed_two <- list(b = num(coef(fe2)[2:3]), se = num(coef(summary(fe2))[2:3, 2]), df = fe2$df.residual)
dl$inside <- interaction(dl$region, dl$clinic, drop = TRUE)
fe3 <- lm(score1 ~ age + income + factor(region) + inside, dl)
ref$fixed_nested <- list(b = num(coef(fe3)[2:3]), se = num(coef(summary(fe3))[2:3, 2]), df = fe3$df.residual)
# With a weight: the estimates and standard errors are svyglm's. The p
# values use the design's degrees of freedom less the three listed terms;
# svyglm would also take one off for each clinic.
# (A weight alone: the whole sample, the cases the model leaves out a domain of it.)
dw <- subset(wo, complete.cases(d[, c("score1", "age", "income")]))
with_p <- function(m, design_df, rows) { s <- coef(summary(m))[rows, , drop = FALSE]; t <- num(s[, 3]); list(b = num(s[, 1]), se = num(s[, 2]), stat = t, p = 2 * pt(-abs(t), design_df - length(rows))) }
few <- svyglm(score1 ~ genderf + age + income + factor(clinic), dw)
ref$fixed_linear_weighted <- with_p(few, nrow(dl) - 1, rows)
fed <- svyglm(score1 ~ genderf + age + income + factor(clinic), des)
ref$fixed_linear_design <- with_p(fed, degf(subset(des, !is.na(age) & !is.na(income))), rows)
# Logistic and Poisson models with a dummy for every clinic.
da <- d[!is.na(d$age), ]
flog <- glm(satisfied ~ genderf + age + factor(clinic), binomial, da)
s2 <- coef(summary(flog))[2:3, ]
ref$fixed_logistic <- list(b = num(s2[, 1]), se = num(s2[, 2]), stat = num(s2[, 3]), p = num(s2[, 4]))
ref$fixed_logistic_cluster <- cl(flog, Inf, 2:3)
ref$fixed_logistic_design <- with_p(svyglm(satisfied ~ genderf + age + factor(clinic), des, family = quasibinomial), degf(subset(des, !is.na(age))), 2:3)
fpo <- glm(visits ~ genderf + age + factor(clinic), poisson, da); s3 <- coef(summary(fpo))[2:3, ]
ref$fixed_poisson <- list(b = num(s3[, 1]), se = num(s3[, 2]), stat = num(s3[, 3]), p = num(s3[, 4]))

# ------------------------------------------------------------------ a weight, and the model's own cluster
# The file has only a weight; the model names the clinic as its cluster.
byclinic <- svydesign(ids = ~clinic, weights = ~wt, data = d)
ref$weighted_cluster_linear <- c(co(svyglm(score1 ~ genderf + age + income, byclinic)))
ref$weighted_cluster_logistic <- c(co(svyglm(satisfied ~ genderf + age + score1, byclinic, family = quasibinomial)))

# ------------------------------------------------------------------ outcomes with several categories
# Multinomial: VGAM fits the weighted model, and the survey package turns its
# influence functions into the design's covariance. This is what
# svyVGAM::svy_vglm does, line for line, with one addition: cases a missing
# value leaves out stay in the design with an influence of nought (a domain,
# as svyglm treats them). svyVGAM prints z tests; Stats Studio uses t with
# the design's degrees of freedom less the predictors' columns, the rule
# svyglm has for two categories, so the p values here are worked out that way.
suppressPackageStartupMessages(library(VGAM))
d$transportf <- factor(d$transport); d$q1f <- factor(d$q1)
several <- function(formula, design_of) {
  mf <- model.frame(formula, d, na.action = na.pass)
  used <- complete.cases(mf); dc <- d[used, ]
  design <- design_of(dc)
  fit <- vglm(formula, multinomial(refLevel = 1), data = dc, weights = wt, epsilon = 1e-13, maxit = 100)
  scores <- weights(fit, deriv = TRUE, type = "working")$deriv
  case <- rep(seq_len(NROW(scores)), each = NCOL(scores))
  inf <- (rowsum(as.vector(t(scores)) * model.matrix(fit), case, reorder = FALSE) %*% vcov(fit)) / dc$wt
  if (nrow(design$variables) == nrow(d)) { all_rows <- matrix(0, nrow(d), ncol(inf)); all_rows[used, ] <- inf; inf <- all_rows; design_used <- subset(design, used) } else design_used <- design
  V <- vcov(svytotal(inf, design))
  M <- NCOL(scores); p <- length(coef(fit)) / M
  by_category <- as.vector(matrix(seq_len(M * p), nrow = p, byrow = TRUE))   # VGAM lists term by term; this lists category by category
  b <- num(coef(fit))[by_category]; V <- V[by_category, by_category]; se <- sqrt(diag(V))
  df <- degf(design_used) - (p - 1)
  slopes <- which(rep(seq_len(p), M) > 1); wald <- num(t(b[slopes]) %*% solve(V[slopes, slopes]) %*% b[slopes]) / length(slopes)
  list(levels = levels(model.response(model.frame(formula, dc))), b = b, se = se, stat = b / se, p = 2 * pt(-abs(b / se), df), df = df, n = nrow(dc),
       F = wald, df1 = length(slopes), pF = pf(wald, length(slopes), df, lower.tail = FALSE))
}
ref$multinomial_design <- several(transportf ~ genderf + age + income, function(dc) des)
ref$multinomial_weighted <- several(transportf ~ genderf + age + income, function(dc) wo)

# Ordinal: survey::svyolr. Left to itself it climbs by BFGS and takes its
# curvature by differences a thousandth wide, which is good to three digits
# of a standard error (and fails outright on a predictor in the tens of
# thousands, such as income, so none is used here). So it is started from
# the exact estimates of ordinal::clm, which uses Newton's method, and told
# to take its differences much finer. clm's own curvature then checks that
# half of the sandwich again.
ordered_model <- function(formula, design, method) {
  used <- complete.cases(model.frame(formula, design$variables, na.action = na.pass))
  exact <- ordinal::clm(formula, data = design$variables[used, ], weights = wt, link = if (method == "logistic") "logit" else "probit")
  zeta <- num(exact$alpha); start <- c(num(exact$beta), zeta[1], log(diff(zeta)))
  m <- svyolr(formula, design, method = method, start = start, control = list(reltol = 1e-15, maxit = 2000, ndeps = rep(1e-5, length(start))))
  b <- c(num(m$coefficients), num(m$zeta)); se <- sqrt(num(diag(vcov(m)))); q <- length(m$coefficients); df <- m$df.residual
  wald <- num(t(b[1:q]) %*% solve(vcov(m)[1:q, 1:q]) %*% b[1:q]) / q
  list(b = b, se = se, stat = b / se, p = 2 * pt(-abs(b / se), df), df = df, n = nrow(m$survey.design$variables), F = wald, df1 = q, pF = pf(wald, q, df, lower.tail = FALSE))
}
# Crosstabs' intervals on column percentages: each column (a gender) is a
# domain of the sample, each cell a proportion in it, on the logit scale
# with the domain's own degrees of freedom. The Total column is the whole
# sample. Both with strata and clusters and with a weight alone.
column_cis <- function(design) {
  cell <- function(k, sub) {
    p <- svyciprop(as.formula(paste0("~I(region == ", k, ")")), sub, method = "logit", df = degf(sub))
    c(num(attr(p, "ci")[1]), num(attr(p, "ci")[2]))
  }
  groups <- c(lapply(sort(unique(d$gender)), function(g) subset(design, gender == g)), list(design))
  lapply(groups, function(sub) do.call(rbind, lapply(sort(unique(d$region)), cell, sub = sub)))
}
ref$crosstab_ci_design <- column_cis(des)
ref$crosstab_ci_weighted <- column_cis(svydesign(ids = ~1, weights = ~wt, data = d))

weight_only <- function(vars) subset(wo, complete.cases(d[, vars]))
ref$ordinal_design <- ordered_model(worryf ~ genderf + age + score2, des, "logistic")
ref$ordinal_design_probit <- ordered_model(worryf ~ genderf + age + score2, des, "probit")
ref$ordinal_five <- ordered_model(q1f ~ genderf + age + score1, update(des, q1f = factor(q1)), "logistic")
ref$ordinal_weighted <- ordered_model(worryf ~ genderf + age + score2, weight_only(c("worry", "gender", "age", "score2")), "logistic")
exact <- ordinal::clm(worryf ~ genderf + age + score2, data = d, weights = wt, link = "logit")
q <- 3; back <- c(length(coef(exact)) - (q - 1):0, 1:(length(coef(exact)) - q))      # clm lists the thresholds first
ref$ordinal_exact <- list(b = num(coef(exact))[back], bread = num(sqrt(diag(vcov(exact)[back, back]))), bread_cross = num(vcov(exact)[back, back][1, ]))

# ------------------------------------------------------------------ reliability
# Cronbach's alpha from the weighted covariance matrix, as svycralpha has it,
# with a standard error by the delta method on the weighted moments.
items <- c("q1", "q2", "q3", "q4")
scale_of <- function(design) {
  use <- subset(design, complete.cases(d[, items]))
  own <- Reduce(`+`, lapply(items, function(v) use$variables[[v]]^2)); all <- Reduce(`+`, use$variables[items])
  use <- update(use, own = own, all = all, all2 = all^2)
  a <- svycontrast(svymean(~q1 + q2 + q3 + q4 + own + all + all2, use),
                   quote(4 / 3 * (1 - (own - q1^2 - q2^2 - q3^2 - q4^2) / (all2 - all^2))))
  V <- as.matrix(svyvar(~q1 + q2 + q3 + q4, use)); attr(V, "var") <- NULL; V <- V[1:4, 1:4]; C <- cov2cor(V)
  without <- sapply(1:4, function(j) 3 / 2 * (1 - sum(diag(V[-j, -j])) / sum(V[-j, -j])))
  rest <- sapply(1:4, function(j) sum(V[j, -j]) / sqrt(V[j, j] * sum(V[-j, -j])))
  half <- qt(0.975, degf(use)) * num(SE(a)) / (1 - num(coef(a)))
  list(n = nrow(use$variables), alpha = num(coef(a)), svycralpha = num(svycralpha(~q1 + q2 + q3 + q4, use)), se = num(SE(a)), df = degf(use),
       lo = 1 - (1 - num(coef(a))) * exp(half), hi = 1 - (1 - num(coef(a))) * exp(-half), rbar = mean(C[upper.tri(C)]),
       mean = num(coef(svymean(~all, use))), sd = sqrt(num(coef(svyvar(~all, use)))), rest = rest, without = without)
}
ref$reliability_design <- scale_of(des)
ref$reliability_weighted <- scale_of(wo)

# ------------------------------------------------------------------ a grid of questions
# The share giving each answer, the share of high answers (4 or 5) with its
# logit interval, and that share in each group with the Rao-Scott test. Then
# the tests of the questions together, corrected by Holm's method.
grid_of <- function(design, by) {
  asked <- c("q1", "q2", "q3", "q4")
  each <- lapply(asked, function(q) {
    use <- subset(design, !is.na(d[[q]]))
    use <- update(use, answer = factor(use$variables[[q]], levels = 1:5), high = as.numeric(use$variables[[q]] >= 4), group = factor(use$variables[[by]]))
    p <- svyciprop(~high, use, method = "logit", df = degf(use))
    list(shares = num(coef(svymean(~answer, use))), high = num(coef(p)), lo = num(attr(p, "ci")[1]), hi = num(attr(p, "ci")[2]),
         groups = num(svyby(~high, ~group, use, svymean)$high), means = num(svyby(as.formula(paste0("~", q)), ~group, use, svymean)[[q]]),
         p = num(svychisq(~high + group, use)$p.value), p_mean = num(regTermTest(svyglm(as.formula(paste(q, "~ group")), use), ~group)$p))
  })
  list(each = each, holm = num(p.adjust(sapply(each, `[[`, "p"), "holm")), holm_mean = num(p.adjust(sapply(each, `[[`, "p_mean"), "holm")))
}
ref$grid_design <- grid_of(des, "gender")
ref$grid_weighted <- grid_of(wo, "worry")

# ------------------------------------------------------------------ the change between waves
# The share of high answers and the mean in each group taken as a wave, and
# the last against the one before and against the first, over every case that
# answered: the groups are domains of one sample.
change_of <- function(design, by) {
  asked <- c("q1", "q2", "q3", "q4")
  one <- function(y, use) {
    m <- svyby(as.formula(paste0("~", y)), ~group, use, svymean, covmat = TRUE)
    k <- nrow(m); df <- degf(use)
    against <- function(base) {
      put <- rep(0, k); put[k] <- 1; put[base] <- -1
      s <- svycontrast(m, setNames(put, names(coef(m)))); half <- qt(.975, df) * num(SE(s))
      list(d = num(coef(s)), lo = num(coef(s)) - half, hi = num(coef(s)) + half, p = 2 * pt(-abs(num(coef(s)) / num(SE(s))), df))
    }
    list(each = num(coef(m)), previous = against(k - 1), first = against(1))
  }
  lapply(asked, function(q) {
    use <- subset(design, !is.na(d[[q]]))
    use <- update(use, high = as.numeric(use$variables[[q]] >= 4), group = factor(use$variables[[by]]))
    list(share = one("high", use), mean = one(q, use))
  })
}
ref$change_design <- change_of(des, "worry")
ref$change_weighted <- change_of(wo, "worry")

write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "design_reference.json")
cat("Wrote design_reference.json:", length(ref), "sets of figures\n")
