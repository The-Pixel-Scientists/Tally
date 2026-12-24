# Makes drivers_reference.json: R squared shared out among predictors, for
# ../test_drivers.py. R's relaimpo package calls this "lmg"; here it is
# worked out from its definition, with lm() on every set of the predictors.
# The standard errors are jackknife ones (survey::withReplicates), a
# different route from Tally's linearised ones, so the two agree closely and
# not to the last digit.
#
# It reads ../data/study.csv and changes no data:
#     Rscript make_drivers_reference.R
# Needs R with: survey jsonlite. It takes about a minute.

suppressPackageStartupMessages({ library(jsonlite); library(survey) })
options(digits = 15, survey.lonely.psu = "adjust")
d <- read.csv("../data/study.csv")
d$regionf <- factor(d$region)
predictors <- c("age", "score2", "score3", "regionf")
d <- d[complete.cases(d[c("score1", predictors)]), ]

columns <- function(n) if (is.factor(d[[n]])) model.matrix(~ d[[n]])[, -1, drop = FALSE] else as.matrix(d[[n]])
parts <- lapply(setNames(predictors, predictors), columns)
r2 <- function(chosen, w) {
  X <- do.call(cbind, c(list(rep(1, nrow(d))), parts[chosen]))
  f <- lm.wfit(X, d$score1, w)
  1 - sum(w * f$residuals^2) / sum(w * (d$score1 - weighted.mean(d$score1, w))^2)
}
sets <- function(x) c(list(character(0)), unlist(lapply(seq_along(x), function(s) combn(x, s, simplify = FALSE)), recursive = FALSE))
all_sets <- sets(predictors); key <- function(s) paste(c("of", sort(s)), collapse = "+")
lmg <- function(w) {
  known <- setNames(vapply(all_sets, r2, 0, w = w), vapply(all_sets, key, ""))
  p <- length(predictors)
  part <- vapply(predictors, function(n) sum(vapply(sets(setdiff(predictors, n)), function(s)
    (known[[key(c(s, n))]] - known[[key(s)]]) / (p * choose(p - 1, length(s))), 0)), 0)
  whole <- known[[key(predictors)]]
  c(whole, part, part / whole)
}
one <- function(design) {
  got <- withReplicates(design, function(w, data) lmg(w))
  p <- length(predictors); v <- as.numeric(got); se <- sqrt(diag(attr(got, "var")))
  list(r2 = v[1], part = v[2:(p + 1)], share = v[(p + 2):(2 * p + 1)], se = se[(p + 2):(2 * p + 1)])
}
ref <- list(
  predictors = predictors, n = nrow(d),
  plain = one(as.svrepdesign(svydesign(ids = ~1, weights = ~1, data = d), type = "JK1")),
  weighted = one(as.svrepdesign(svydesign(ids = ~1, weights = ~wt, data = d), type = "JK1")),
  design = one(as.svrepdesign(svydesign(ids = ~clinic, strata = ~region, weights = ~wt, data = d, nest = TRUE), type = "JKn"))
)
write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "drivers_reference.json")
