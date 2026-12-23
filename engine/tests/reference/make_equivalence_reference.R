# Makes equivalence_reference.json: the two one-sided t-tests of an
# equivalence test, from base R's t.test with the margin as mu, and with a
# weight on from survey's estimate, standard error and degrees of freedom.
# ../test_equivalence.py compares the engine with these.
#
# Run from this folder:  Rscript make_equivalence_reference.R
# Needs R with: survey jsonlite. It only reads the made-up data.

suppressPackageStartupMessages({ library(survey); library(jsonlite) })
options(digits = 15, survey.lonely.psu = "adjust")
d <- read.csv("../data/study.csv"); d$genderf <- factor(d$gender); d$diff <- d$score1 - d$score2
num <- function(x) unname(as.numeric(x))
ref <- list()

# Both one-sided tests against a margin of m, and the 90% interval.
tost <- function(m, ...) {
  low <- t.test(..., mu = -m, alternative = "greater"); high <- t.test(..., mu = m, alternative = "less")
  k <- t.test(..., conf.level = .90); any <- t.test(...)
  list(m = m, t_low = num(low$statistic), p_low = num(low$p.value), t_high = num(high$statistic), p_high = num(high$p.value),
       df = num(low$parameter), lo = num(k$conf.int[1]), hi = num(k$conf.int[2]), p_any = num(any$p.value))
}
scores <- function(g) na.omit(d$score1[d$gender == g]); a <- scores(1); b <- scores(2)
pooled <- sqrt(((length(a) - 1) * var(a) + (length(b) - 1) * var(b)) / (length(a) + length(b) - 2))
ref$groups_raw <- tost(3, a, b)
ref$groups_sd <- tost(0.2 * pooled, a, b)
ref$groups_95 <- as.list(setNames(num(t.test(a, b, conf.level = .95)$conf.int), c("lo", "hi")))
ref$paired_raw <- tost(2, d$score1, d$score2, paired = TRUE)
ref$paired_sd <- tost(0.3 * sd(d$diff, na.rm = TRUE), d$score1, d$score2, paired = TRUE)

# With a weight on, and with strata and clusters.
by_hand <- function(m, est, se, df) list(m = m, t_low = (est + m) / se, p_low = pt((est + m) / se, df, lower.tail = FALSE), t_high = (est - m) / se, p_high = pt((est - m) / se, df),
                                         df = df, lo = est - qt(.95, df) * se, hi = est + qt(.95, df) * se, p_any = 2 * pt(-abs(est / se), df))
for (kind in c("weighted", "clustered")) {
  des <- if (kind == "weighted") svydesign(ids = ~1, weights = ~wt, data = d) else svydesign(ids = ~clinic, strata = ~region, weights = ~wt, data = d, nest = TRUE)
  tt <- svyttest(score1 ~ genderf, des); est <- -num(tt$estimate)      # svyttest gives the second group minus the first
  ref[[paste0("groups_", kind)]] <- by_hand(3, est, abs(est / num(tt$statistic)), num(tt$parameter))
  both <- subset(des, !is.na(diff)); md <- svymean(~diff, both)
  ref[[paste0("paired_", kind)]] <- by_hand(2, num(coef(md)), num(SE(md)), degf(both))
}
write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "equivalence_reference.json")
