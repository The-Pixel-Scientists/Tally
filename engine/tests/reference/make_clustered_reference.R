# Makes ../data/clustered.csv (made-up pupils in schools) and
# clustered_reference.json: mixed models of a yes-or-no answer and of counts,
# for ../test_multilevel.py.
#
#     Rscript make_clustered_reference.R
# Needs R with: lme4 glmmTMB statmod jsonlite.
#
# With a varying level only, lme4's 25-point quadrature is the reference.
# With a varying effect too, lme4 and glmmTMB offer one point (Laplace), so
# the likelihood is written out here: a plain product grid, laid on each
# school's own mode, which shares no code with Tally.

suppressPackageStartupMessages({ library(jsonlite); library(lme4); library(glmmTMB) })
options(digits = 15)
set.seed(20261224)
n <- 700; k <- 40
school <- sample(k, n, TRUE)
level <- rnorm(k, 0, 0.9); effect <- rnorm(k, 0, 0.5)
hours <- round(rnorm(n, 20, 6), 1); kind <- sample(3, n, TRUE)
z <- (hours - 20) / 6
eta <- -0.3 + 0.5 * z + c(0, 0.5, -0.6)[kind] + level[school] + effect[school] * z
d <- data.frame(school, hours, kind, passed = rbinom(n, 1, plogis(eta)), absences = rpois(n, exp(0.3 + 0.5 * eta)),
                late = rnbinom(n, size = 1.5, mu = exp(0.5 + 0.5 * eta)))
write.csv(d, "../data/clustered.csv", row.names = FALSE)
d$kindf <- factor(d$kind)

tight <- glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 1e6, rhoend = 1e-9), check.conv.grad = "ignore", check.conv.hess = "ignore")
at <- round(seq(1, n, length.out = 30))
given <- function(m, y, constant = 0) list(b = unname(fixef(m)), se = unname(sqrt(diag(as.matrix(vcov(m))))), between = VarCorr(m)$school[1], ll = as.numeric(logLik(m)) + constant, row = at - 1, fitted = unname(fitted(m))[at])
yes <- glmer(passed ~ hours + kindf + (1 | school), d, binomial, nAGQ = 25, control = tight)
count <- glmer(absences ~ hours + kindf + (1 | school), d, poisson, nAGQ = 25, control = tight)

r <- statmod::gauss.quad(17, "hermite"); rule <- list(x = r$nodes, w = r$weights)
grid <- expand.grid(a = seq_along(rule$x), b = seq_along(rule$x))
gx <- sqrt(2) * cbind(rule$x[grid$a], rule$x[grid$b])
gw <- log(rule$w[grid$a]) + log(rule$w[grid$b]) + rowSums(gx^2) / 2 + log(2)
X <- cbind(1, z, d$kind == 2, d$kind == 3)
marginal <- function(par, y, density, m) {
  L <- matrix(c(par[5], par[6], 0, par[7]), 2)
  fixed <- drop(X %*% par[1:4]); total <- 0
  for (s in unique(d$school)) {
    i <- d$school == s; V <- cbind(1, z[i]) %*% L
    f <- function(u) sum(density$ll(y[i], fixed[i] + drop(V %*% u))) - sum(u^2) / 2 - log(2 * pi)
    u <- c(0, 0)
    repeat {                                  # Newton's method to the school's mode, a step halved until it climbs
      mu <- density$mu(fixed[i] + drop(V %*% u))
      H <- crossprod(V * density$bend(mu), V) + diag(2)
      step <- drop(solve(H, crossprod(V, y[i] - mu) - u))
      while (!isTRUE(f(u + step) >= f(u) - 1e-10)) step <- step / 2
      u <- u + step
      if (max(abs(step)) < 1e-9) break
    }
    R <- t(chol(solve(H)))
    v <- apply(gx, 1, function(x) f(u + drop(R %*% x))) + gw
    total <- total + max(v) + log(sum(exp(v - max(v)))) + log(det(R))
  }
  total
}
passes <- list(ll = function(y, eta) y * eta - log1p(exp(eta)), mu = plogis, bend = function(mu) mu * (1 - mu))
counts <- list(ll = function(y, eta) y * eta - exp(eta) - lgamma(y + 1), mu = exp, bend = identity)
own <- function(y, density, start) {
  o <- optim(start, function(p) -marginal(p, y, density), method = "BFGS", control = list(reltol = 1e-13, maxit = 300))
  L <- matrix(c(o$par[5], o$par[6], 0, o$par[7]), 2); D <- L %*% t(L); Tr <- matrix(c(1, 0, -20 / 6, 1 / 6), 2)
  b <- o$par[1:4]; J <- diag(4); J[1, 2] <- -20 / 6; J[2, 2] <- 1 / 6
  H <- optimHess(o$par, function(p) -marginal(p, y, density), control = list(ndeps = rep(1e-3, 7)))
  C <- J %*% solve(H)[1:4, 1:4] %*% t(J)
  list(b = drop(J %*% b), se = sqrt(diag(C)), between = as.numeric(Tr %*% D %*% t(Tr)), ll = -o$value)
}
spread <- glmmTMB(late ~ hours + kindf + (1 | school), d, nbinom2)
ref <- list(
  logit = given(yes, d$passed),
  poisson = given(count, d$absences, sum(dpois(d$absences, d$absences, log = TRUE)) ),
  negbin = list(b = unname(fixef(spread)$cond), se = unname(sqrt(diag(vcov(spread)$cond))), between = VarCorr(spread)$cond$school[1], ll = as.numeric(logLik(spread)), theta = sigma(spread)),
  logit_slope = own(d$passed, passes, c(-0.3, 0.5, 0.5, -0.6, 0.9, 0, 0.5)),
  poisson_slope = own(d$absences, counts, c(0.2, 0.25, 0.25, -0.3, 0.5, 0, 0.25)))
write(toJSON(ref, digits = NA, auto_unbox = TRUE, pretty = TRUE), "clustered_reference.json")
