# Degrees of freedom of a linear mixed model by Satterthwaite's method, as
# lmerTest gives them, the standard errors of a GEE and the
# intervals of a meta-analysis of few studies, for ../test_freedom.py. It reads ../data/study.csv and
# changes no data. Eight clinics only, half of them of one kind and half of
# the other, as a trial of whole clinics has.
#
# Run from this folder:  Rscript make_freedom_reference.R
suppressMessages({library(lmerTest); library(jsonlite); library(clubSandwich)})
# What a GEE with an independent working correlation should give: CR3 is Mancl and DeRouen's correction, and
# naive-tp a t with the clusters less the coefficients.
g <- read.csv("../data/study.csv"); g <- g[complete.cases(g[, c("score1", "satisfied", "age", "gender", "clinic")]), ]
clubbed <- function(m) { s <- coef_test(m, vcov = "CR3", cluster = g$clinic, test = "naive-tp"); list(b = s$beta, se = s$SE, p = s$p_tp) }
d <- read.csv("../data/study.csv")
d <- d[d$clinic <= 8, c("score1", "score2", "age", "region", "clinic")]
d <- d[complete.cases(d), ]
d$kind <- d$clinic %% 2
d$moved <- d$score1 + 3 * cos(d$clinic) + d$score2 * sin(d$clinic) / 5
exact <- lmerControl(optimizer = "bobyqa", optCtrl = list(rhoend = 1e-10), check.conv.singular = "ignore")
of <- function(f, reml = TRUE) {
  m <- lmerTest::lmer(f, d, REML = reml, control = exact)
  s <- unname(coef(summary(m))); a <- anova(m); a <- a[nrow(a), ]
  list(b = s[, 1], se = s[, 2], df = s[, 3], t = s[, 4], p = s[, 5], f = a[["F value"]], dfe = a[["DenDF"]], pf = a[["Pr(>F)"]])
}
# Meta-analyses of few studies: rma's "adhoc" test is Hartung and Knapp's, kept from being narrower than the plain one.
s <- read.csv("../data/studies.csv"); pooled <- function(rows, m) { r <- metafor::rma(yi, sei = sei, data = s[rows, ], method = m, test = "adhoc", control = if (m == "REML") list(threshold = 1e-12, maxiter = 1000) else list()); p <- predict(r)
  list(est = c(r$beta), lo = r$ci.lb, hi = r$ci.ub, p = r$pval, pi_lo = p$pi.lb, pi_hi = p$pi.ub) }
write_json(list(n = nrow(d), one = of(score1 ~ age + kind + (1 | clinic)), ml = of(score1 ~ age + kind + (1 | clinic), FALSE),
                gee = clubbed(lm(score1 ~ factor(gender) + age, g)), gee_logit = clubbed(glm(satisfied ~ factor(gender) + age, binomial, g, epsilon = 1e-14)),
                few = pooled(1:5, "REML"), few_dl = pooled(1:5, "DL"), alike = pooled(c(1, 2, 7), "REML"),
                slope = of(moved ~ score2 + kind + (1 + score2 | clinic)), none = of(age ~ score2 + (1 | clinic)),
                both = of(score1 ~ kind * factor(region) + (1 | clinic))),
           "freedom_reference.json", auto_unbox = TRUE, digits = 10, pretty = TRUE)
