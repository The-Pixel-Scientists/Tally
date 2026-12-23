# Makes effects_reference.json: what each kind of regression predicts at the
# two ends of a measure, with the other predictors held at their averages,
# and its 95% band, from R's effects package (Fox and Weisberg). The engine's
# "predicted" charts are held to it, and the ranked distributions to R's ecdf
# (../test_every_chart.py).
#
# Run from this folder:  Rscript make_effects_reference.R
# Needs R with: effects MASS nnet survey jsonlite (r-cran- and each name on
# Ubuntu or Debian). It only reads the made-up data.

suppressPackageStartupMessages({ library(effects); library(MASS); library(nnet); library(survey); library(jsonlite) })
options(digits = 15, contrasts = c("contr.treatment", "contr.poly"))
d <- read.csv("../data/study.csv"); d$genderf <- factor(d$gender)
num <- function(x) unname(as.numeric(x))
whole <- function(...) d[complete.cases(d[, c(...)]), ]
ends <- function(m) list(age = range(m$age))
one <- function(f, m) { e <- summary(Effect("age", f, xlevels = ends(m))); list(fit = num(e$effect), lo = num(e$lower), hi = num(e$upper)) }
many <- function(f, m) {
  e <- Effect("age", f, xlevels = ends(m)); k <- ncol(e$prob)
  row <- function(j) list(fit = num(e$prob[, j]), lo = num(e$lower.prob[, j]), hi = num(e$upper.prob[, j]))
  setNames(lapply(seq_len(k), row), sub("^prob\\.X?", "", colnames(e$prob)))
}
ref <- list()

m <- whole("score1", "age", "income", "genderf")
ref$linear <- one(lm(score1 ~ age + income + genderf, m), m)
m <- whole("visits", "age", "genderf")
ref$poisson <- one(glm(visits ~ age + genderf, poisson, m), m)
ref$probit <- one(glm(satisfied ~ age + genderf, binomial("probit"), m, control = list(epsilon = 1e-14)), m)
ref$multinomial <- many(multinom(transport ~ age + genderf, m, trace = FALSE, reltol = 1e-14, maxit = 2000, Hess = TRUE), m)
m$worryf <- factor(m$worry)
ref$ordinal <- many(polr(worryf ~ age + genderf, m, Hess = TRUE, control = list(reltol = 1e-15, maxit = 2000)), m)

# With a weight on: the design-based fit, at the weighted averages, on the design's degrees of freedom less the predictors.
m <- whole("score1", "age", "genderf")
f <- svyglm(score1 ~ age + genderf, svydesign(ids = ~1, weights = ~wt, data = m))
L <- cbind(1, range(m$age), weighted.mean(m$genderf == "2", m$wt))
fit <- num(L %*% coef(f)); half <- qt(.975, f$df.residual) * sqrt(diag(L %*% vcov(f) %*% t(L)))
ref$linear_weighted <- list(fit = fit, lo = num(fit - half), hi = num(fit + half))

at <- c(40, 55, 60.2, 75)
ref$ecdf <- list(at = at, share = lapply(split(d$score1, d$region), function(x) ecdf(x)(at)))
write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "effects_reference.json")
