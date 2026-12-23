# Makes effects_reference.json: what each kind of regression predicts at the
# two ends of a measure, with the other predictors held at their averages,
# and its 95% band, from R's effects package (Fox and Weisberg). The engine's
# "predicted" charts are held to it, and the ranked distributions to R's ecdf
# (../test_every_chart.py).
#
# Run from this folder:  Rscript make_effects_reference.R
# Needs R with: effects MASS nnet survey VGAM ordinal numDeriv jsonlite
# (r-cran- and each name in small letters on Ubuntu or Debian). It only reads
# the made-up data.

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

# Rates: effects takes a model's exposure as an offset, held here at log(1), one unit of it.
m <- whole("visits", "score1", "age", "genderf")
per_unit <- function(f) { e <- summary(Effect("age", f, xlevels = ends(m), offset = 0)); list(fit = num(e$effect), lo = num(e$lower), hi = num(e$upper)) }
ref$poisson_exposure <- per_unit(glm(visits ~ age + genderf + offset(log(score1)), poisson, m, control = list(epsilon = 1e-14)))
m <- whole("visits", "age", "genderf")
ref$negbin <- one(glm.nb(visits ~ age + genderf, m, control = glm.control(epsilon = 1e-12, maxit = 100)), m)
m <- whole("income", "age", "genderf")
ref$gamma <- one(glm(income ~ age + genderf, Gamma("log"), m, control = list(epsilon = 1e-14)), m)

# The chance of each category from an ordinal probit model, and with a weight
# on: effects does not take these fits, so its method is applied to them here.
# Each chance is put on the log-odds scale and its slopes against the
# coefficients are taken by differences (numDeriv), so nothing rests on the
# engine's own algebra.
by_hand <- function(chances, b, V, df, levels) {
  logit <- function(b, i) qlogis(chances(b, L[i, ]))
  side <- lapply(1:2, function(i) { J <- numDeriv::jacobian(logit, b, i = i); list(est = logit(b, i), half = qt(.975, df) * sqrt(diag(J %*% V %*% t(J)))) })
  row <- function(j) { v <- function(s) sapply(side, function(x) plogis(x$est[j] + s * x$half[j])); list(fit = v(0), lo = v(-1), hi = v(1)) }
  setNames(lapply(seq_along(levels), row), levels)
}
cuts <- function(link) function(b, x) diff(c(0, link(b[-(1:2)] - sum(x * b[1:2])), 1))
m <- whole("worry", "age", "genderf"); m$worryf <- factor(m$worry)
L <- cbind(range(m$age), mean(m$genderf == "2"))
f <- polr(worryf ~ age + genderf, m, method = "probit", Hess = TRUE, control = list(reltol = 1e-15, maxit = 2000))
ref$ordinal_probit <- by_hand(cuts(pnorm), c(num(coef(f)), num(f$zeta)), vcov(f), Inf, levels(m$worryf))

suppressPackageStartupMessages(library(VGAM))
m <- whole("transport", "age", "genderf"); m$transportf <- factor(m$transport)
des <- svydesign(ids = ~1, weights = ~wt, data = m)
L <- cbind(1, range(m$age), weighted.mean(m$genderf == "2", m$wt))
f <- vglm(transportf ~ age + genderf, multinomial(refLevel = 1), data = m, weights = wt, epsilon = 1e-13, maxit = 100)
s <- weights(f, deriv = TRUE, type = "working")$deriv                                       # the sandwich of make_design_reference.R
inf <- (rowsum(as.vector(t(s)) * model.matrix(f), rep(seq_len(nrow(s)), each = ncol(s)), reorder = FALSE) %*% vcov(f)) / m$wt
softmax <- function(b, x) { eta <- c(0, x %*% matrix(b, nrow = 3, byrow = TRUE)); exp(eta) / sum(exp(eta)) }
ref$multinomial_weighted <- by_hand(softmax, num(coef(f)), vcov(svytotal(inf, des)), degf(des) - 2, levels(m$transportf))

m <- whole("worry", "age", "genderf"); m$worryf <- factor(m$worry)
des <- svydesign(ids = ~1, weights = ~wt, data = m)
L <- cbind(range(m$age), weighted.mean(m$genderf == "2", m$wt))
start <- ordinal::clm(worryf ~ age + genderf, data = m, weights = wt); z <- num(start$alpha); start <- c(num(start$beta), z[1], log(diff(z)))
f <- svyolr(worryf ~ age + genderf, des, start = start, control = list(reltol = 1e-15, maxit = 2000, ndeps = rep(1e-5, length(start))))
ref$ordinal_weighted <- by_hand(cuts(plogis), c(num(f$coefficients), num(f$zeta)), vcov(f), degf(des) - 2, levels(m$worryf))

at <- c(40, 55, 60.2, 75)
ref$ecdf <- list(at = at, share = lapply(split(d$score1, d$region), function(x) ecdf(x)(at)))
write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "effects_reference.json")
