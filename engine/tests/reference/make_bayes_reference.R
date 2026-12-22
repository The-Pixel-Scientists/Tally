# Makes bayes_reference.json: the figures R's BayesFactor package gives for
# the Bayesian tests, which ../test_bayes.py compares with the engine's.
#
# It reads ../data/study.csv (written by make_reference.R) and changes no
# data, so run it whenever a Bayesian analysis is added:
#     Rscript make_bayes_reference.R
# Needs R with: BayesFactor jsonlite. It takes about a minute.
#
# The Bayes factors are worked out by numerical integration, so they agree
# with the engine's closely (each entry's `error` is BayesFactor's own
# estimate of its relative error). The posteriors are drawn by simulation
# here and integrated exactly in the engine, so each comes with its standard
# deviation and is compared to within a small share of it.

suppressPackageStartupMessages({ library(jsonlite); library(BayesFactor) })
options(digits = 15)
set.seed(20261222)
DRAWS <- 100000
ref <- list()
num <- function(x) unname(as.numeric(x))
bf <- function(b) { e <- extractBF(b); list(bf = num(e$bf), error = num(e$error)) }
post <- function(x) { x <- num(x); q <- num(quantile(x, c(.025, .5, .975))); list(mean = mean(x), sd = sd(x), lo = q[1], median = q[2], hi = q[3]) }
draw <- function(b) as.matrix(posterior(b, iterations = DRAWS, progress = FALSE))
WIDTHS <- c("medium", "wide", "ultrawide")

d <- read.csv("../data/study.csv")
d$regionf <- factor(d$region)

# ------------------------------------------------------------------ t-tests
one <- function(x, mu) {
  out <- lapply(setNames(WIDTHS, WIDTHS), function(w) bf(ttestBF(x, mu = mu, rscale = w)))
  sides <- extractBF(ttestBF(x, mu = mu, nullInterval = c(0, Inf)))$bf
  p <- draw(ttestBF(x, mu = mu))      # its own delta is mean / sd, so the one from the value tested is worked out here
  c(out, list(higher = num(sides[1]), lower = num(sides[2]), mean = post(p[, "mu"]), delta = post((p[, "mu"] - mu) / sqrt(p[, "sig2"])), n = length(x)))
}
x <- d$score1[!is.na(d$score1)]
ref$ttest_one <- one(x, 60)
ref$ttest_one_far <- bf(ttestBF(x, mu = 40))
both <- d[complete.cases(d[c("score1", "score2")]), ]
ref$ttest_paired <- one(both$score1 - both$score2, 0)

w <- d$score1[d$gender == 1]; m <- d$score1[d$gender == 2]
w <- w[!is.na(w)]; m <- m[!is.na(m)]
sides <- extractBF(ttestBF(w, m, nullInterval = c(0, Inf)))$bf
p <- draw(ttestBF(w, m))
# BayesFactor's beta (x - y) is the first group less the second
ref$ttest_ind <- c(lapply(setNames(WIDTHS, WIDTHS), function(s) bf(ttestBF(w, m, rscale = s))),
                   list(higher = num(sides[1]), lower = num(sides[2]), diff = post(p[, "beta (x - y)"]), delta = post(p[, "delta"]), n = c(length(w), length(m))))
# A small sample, where the prior matters most
ref$ttest_ind_small <- c(bf(ttestBF(w[1:6], m[1:5])), list(delta = post(draw(ttestBF(w[1:6], m[1:5]))[, "delta"])))

# ------------------------------------------------------------------ one-way ANOVA
a <- d[!is.na(d$score1), ]
fit <- function(w, y = "score1") anovaBF(as.formula(paste(y, "~ regionf")), data = a, rscaleFixed = w, progress = FALSE)
ref$anova <- lapply(setNames(WIDTHS, WIDTHS), function(w) bf(fit(w)))
p <- draw(fit("medium"))
means <- sapply(levels(a$regionf), function(l) p[, "mu"] + p[, paste0("regionf-", l)])
ref$anova$means <- lapply(1:4, function(i) post(means[, i]))
ref$anova$diff_1_2 <- post(means[, 1] - means[, 2])
pairs <- combn(4, 2)
ref$anova$pairs <- num(apply(pairs, 2, function(ij) extractBF(ttestBF(a$score1[a$region == ij[1]], a$score1[a$region == ij[2]]))$bf))
ref$anova_score3 <- bf(anovaBF(score3 ~ regionf, data = d[!is.na(d$score3), ], progress = FALSE))

# ------------------------------------------------------------------ correlation
cr <- function(a, b) {
  k <- complete.cases(d[c(a, b)]); x <- d[[a]][k]; y <- d[[b]][k]
  sides <- extractBF(correlationBF(x, y, nullInterval = c(0, 1)))$bf
  c(lapply(setNames(WIDTHS, WIDTHS), function(w) bf(correlationBF(x, y, rscale = w))),
    list(higher = num(sides[1]), lower = num(sides[2]), rho = post(draw(correlationBF(x, y))[, "rho"]), n = sum(k), r = cor(x, y)))
}
ref$cor_score1_score2 <- cr("score1", "score2")
ref$cor_age_visits <- cr("age", "visits")
ref$cor_age_income <- cr("age", "income")

# ------------------------------------------------------------------ crosstab
tab <- table(d$satisfied, d$region)
ct <- function(t, ...) bf(contingencyTableBF(t, ...))
crosstab <- function(t) list(total = ct(t, "jointMulti"), cols = ct(t, "indepMulti", fixedMargin = "cols"), rows = ct(t, "indepMulti", fixedMargin = "rows"),
                             total_2 = ct(t, "jointMulti", priorConcentration = 2), cols_2 = ct(t, "indepMulti", fixedMargin = "cols", priorConcentration = 2),
                             cols_5 = ct(t, "indepMulti", fixedMargin = "cols", priorConcentration = 5), table = unname(unclass(t)))
ref$crosstab_satisfied_region <- crosstab(tab)
ref$crosstab_worry_gender <- crosstab(table(d$worry, d$gender))
# Percentages within a column, and the difference between two columns
two <- table(d$satisfied, d$gender)
ref$crosstab_satisfied_gender <- crosstab(two)
s <- sapply(1:2, function(j) rbeta(1e6, two[2, j] + 1, two[1, j] + 1))
ref$crosstab_satisfied_gender$women <- list(lo = qbeta(.025, two[2, 1] + 1, two[1, 1] + 1), hi = qbeta(.975, two[2, 1] + 1, two[1, 1] + 1))
ref$crosstab_satisfied_gender$diff <- post(s[, 1] - s[, 2])

# ------------------------------------------------------------------ a share
prop <- function(y, n, p0) {
  sides <- extractBF(proportionBF(y, n, p0, nullInterval = c(p0, 1)))$bf
  c(lapply(setNames(WIDTHS, WIDTHS), function(w) bf(proportionBF(y, n, p0, rscale = w))),
    list(higher = num(sides[1]), lower = num(sides[2]), p = post(draw(proportionBF(y, n, p0))[, "p"]), y = y, n = n))
}
ref$proportion_half <- prop(sum(d$satisfied, na.rm = TRUE), sum(!is.na(d$satisfied)), .5)
ref$proportion_third <- prop(sum(d$gender == 1), nrow(d), 1 / 3)

# ------------------------------------------------------------------ linear regression
e <- d[complete.cases(d[c("score1", "age", "visits", "score3")]), ]
RS <- c(medium = "medium", wide = "wide", ultrawide = "ultrawide")
full <- lapply(RS, function(w) bf(lmBF(score1 ~ age + visits + score3, data = e, rscaleCont = w)))
p <- draw(lmBF(score1 ~ age + visits + score3, data = e))
ref$regression <- c(full, list(n = nrow(e), without_age = bf(lmBF(score1 ~ visits + score3, data = e)), without_visits = bf(lmBF(score1 ~ age + score3, data = e)),
                               without_score3 = bf(lmBF(score1 ~ age + visits, data = e)),
                               age = post(p[, "age"]), visits = post(p[, "visits"]), score3 = post(p[, "score3"])))

ref$versions <- list(R = R.version.string, BayesFactor = as.character(packageVersion("BayesFactor")))
write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "bayes_reference.json")
