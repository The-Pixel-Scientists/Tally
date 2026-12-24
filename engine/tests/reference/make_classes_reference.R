# Makes classes_reference.json: latent class models, which
# ../test_latent.py compares the engine with.
#
# Yes/no questions come from the flexmix package. It has no form for a
# question with several answers that some people skipped, nor for a survey
# weight, so for those the likelihood is written out below and climbed from
# many starts, with nothing taken from the engine: optim, on free
# parameters, has the last word on where the top is.
#
# Run from this folder:  Rscript make_classes_reference.R
# Needs R with: flexmix jsonlite. It only reads the made-up data.

suppressPackageStartupMessages({ library(flexmix); library(jsonlite) })
options(digits = 15)
set.seed(20261223)
d <- read.csv("../data/study.csv")
q <- paste0("q", 1:6)
num <- function(x) unname(as.numeric(x))
ref <- list()

# ------------------------------------------------------------------ yes or no: is each answer 4 or 5?
yes <- 1 * (as.matrix(na.omit(d[, q])) >= 4)
one <- function(k) {
  tight <- list(minprior = 0, tolerance = 1e-13, iter.max = 5000)
  f <- if (k == 1) flexmix(yes ~ 1, k = 1, model = FLXMCmvbinary(), control = tight) else {
    rough <- stepFlexmix(yes ~ 1, k = k, nrep = 25, model = FLXMCmvbinary(), control = list(minprior = 0, tolerance = 1e-8, iter.max = 2000), verbose = FALSE)
    flexmix(yes ~ 1, k = k, cluster = posterior(rough), model = FLXMCmvbinary(), control = tight)
  }
  o <- order(-prior(f)); p <- posterior(f)
  list(loglik = num(logLik(f)), parameters = attr(logLik(f), "df"), aic = AIC(f), bic = BIC(f), share = num(prior(f)[o]),
       yes = if (k == 1) num(parameters(f)) else unname(apply(parameters(f)[, o], 2, num)),
       entropy = if (k == 1) NULL else 1 + sum(ifelse(p > 0, p * log(p), 0)) / (nrow(yes) * log(k)), put = num(table(factor(max.col(p), o))))
}
ref$yes_no <- lapply(1:4, one)

# Every possible set of answers against the model with three classes.
f3 <- ref$yes_no[[3]]; sets <- as.matrix(expand.grid(rep(list(0:1), 6)))
P <- num(sapply(seq_len(nrow(sets)), function(i) sum(f3$share * apply(f3$yes * sets[i, ] + (1 - f3$yes) * (1 - sets[i, ]), 2, prod))))
seen <- num(table(factor(apply(yes, 1, paste, collapse = ""), apply(sets, 1, paste, collapse = "")))); E <- nrow(yes) * P
ref$all_sets <- list(g2 = 2 * sum(ifelse(seen > 0, seen * log(seen / E), 0)), x2 = sum((seen - E)^2 / E), df = 2^6 - 1 - f3$parameters)

# ------------------------------------------------------------------ five answers, some skipped, with and without the weight
Y <- as.matrix(d[, q])
loglik_of <- function(share, theta, w) {                       # theta[[item]]: answers by classes
  L <- matrix(log(share), nrow(Y), length(share), byrow = TRUE)
  for (j in seq_along(theta)) { t <- log(theta[[j]])[Y[, j], , drop = FALSE]; t[is.na(t)] <- 0; L <- L + t }
  m <- apply(L, 1, max); list(ll = sum(w * (m + log(rowSums(exp(L - m))))), post = exp(L - m) / rowSums(exp(L - m)))
}
climb <- function(k, w, starts = 30) {
  best <- NULL
  for (s in seq_len(starts)) {
    share <- rep(1 / k, k); theta <- lapply(1:6, function(j) { t <- matrix(runif(5 * k), 5); sweep(t, 2, colSums(t), "/") }); old <- -Inf
    for (i in 1:20000) {
      e <- loglik_of(share, theta, w); r <- e$post * w; share <- colSums(r) / sum(w)
      theta <- lapply(1:6, function(j) { t <- sapply(1:k, function(c) sapply(1:5, function(v) sum(r[which(Y[, j] == v), c]))); pmax(sweep(t, 2, colSums(t), "/"), 1e-12) })
      if (e$ll - old < 1e-11) break; old <- e$ll
    }
    if (is.null(best) || e$ll > best$ll) best <- list(ll = e$ll, share = share, theta = theta)
  }
  # From the top EM found, is there anywhere higher? Free parameters: the log of each figure over the last of its set.
  free <- function(m) c(log(m$share[-k] / m$share[k]), unlist(lapply(m$theta, function(t) log(sweep(t[-5, , drop = FALSE], 2, t[5, ], "/")))))
  back <- function(x) { s <- exp(c(x[seq_len(k - 1)], 0)); at <- k - 1
    list(share = s / sum(s), theta = lapply(1:6, function(j) { t <- rbind(exp(matrix(x[at + 1:(4 * k)], 4)), 1); at <<- at + 4 * k; sweep(t, 2, colSums(t), "/") })) }
  o <- optim(free(best), function(x) { m <- back(x); -loglik_of(m$share, m$theta, w)$ll }, method = "BFGS", control = list(maxit = 200, reltol = 1e-15))
  stopifnot(-o$value - best$ll < 1e-5)
  e <- loglik_of(best$share, best$theta, w); by <- order(-best$share); p <- k - 1 + k * 24; n <- sum(w)
  list(loglik = e$ll, parameters = p, bic = -2 * e$ll + p * log(n), aic = -2 * e$ll + 2 * p, adjusted = -2 * e$ll + p * log((n + 2) / 24), share = num(best$share[by]),
       chance = lapply(best$theta, function(t) unname(t[, by])), entropy = if (k == 1) NULL else 1 + sum(w * ifelse(e$post > 0, e$post * log(e$post), 0)) / (n * log(k)),
       put = num(table(factor(max.col(e$post), by))), theta = best$theta, s = best$share)
}
ones <- rep(1, nrow(d)); fits <- lapply(1:4, climb, w = ones)
# What is left between two questions, from the three classes: Pearson's chi-square on the pair's own table, over its degrees of freedom.
f <- fits[[3]]; pairs <- combn(6, 2)
left <- apply(pairs, 2, function(p) { t <- table(factor(Y[, p[1]], 1:5), factor(Y[, p[2]], 1:5)); E <- sum(t) * f$theta[[p[1]]] %*% diag(f$s) %*% t(f$theta[[p[2]]]); sum((t - E)^2 / E) / 16 })
ref$five <- lapply(fits, function(f) f[!names(f) %in% c("theta", "s")])
ref$left_over <- list(first = q[pairs[1, ]], second = q[pairs[2, ]], figure = num(left))
wf <- climb(3, d$wt * nrow(d) / sum(d$wt)); ref$five_weighted <- wf[!names(wf) %in% c("theta", "s")]
write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "classes_reference.json")
