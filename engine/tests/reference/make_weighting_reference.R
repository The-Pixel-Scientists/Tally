# Makes weighting_reference.json: weights that match a sample to a
# population, as R's survey package works them out (rake, postStratify and
# calibrate). The tests in ../test_weighting.py compare Tally with these.
#
# It reads ../data/study.csv and changes no data:
#     Rscript make_weighting_reference.R
# Needs R with: survey jsonlite.

suppressPackageStartupMessages({ library(jsonlite); library(survey) })
options(digits = 15)
ref <- list()
num <- function(x) unname(as.numeric(x))
d <- read.csv("../data/study.csv")
n <- nrow(d)
tight <- list(maxit = 2000, epsilon = 1e-11 * n)
shares <- function(name, p) setNames(data.frame(seq_along(p), n * p), c(name, "Freq"))
# What the tests compare: the first cases' weights and the sums over all of them, with the average weight 1.
told <- function(w) { w <- num(w) / mean(num(w)); list(first = w[1:15], lo = min(w), hi = max(w), deff = length(w) * sum(w^2) / sum(w)^2) }

gender <- c(.60, .40); region <- c(.40, .30, .10, .20); worry <- c(.20, .30, .50)
even <- svydesign(ids = ~1, weights = ~1, data = transform(d, one = 1))
drawn <- svydesign(ids = ~1, weights = ~wt, data = d)

ref$rake_two <- told(weights(rake(even, list(~gender, ~region), list(shares("gender", gender), shares("region", region)), control = tight)))
ref$rake_from_weight <- told(weights(rake(drawn, list(~gender, ~region, ~worry), list(shares("gender", gender), shares("region", region), shares("worry", worry)), control = tight)))

cells <- expand.grid(region = 1:4, gender = 1:2)          # the order the test gives them in
cells$Freq <- n * c(.10, .15, .12, .13, .18, .12, .11, .09)
ref$cells <- told(weights(postStratify(drawn, ~gender + region, cells[, c("gender", "region", "Freq")])))

# No weight above a cap: the raking distance with its weights cut off at the cap, the case where every weight
# starts at 1 (calibrate's bounds are on the ratio of the new weight to the old).
cap <- 2.5
capped <- make.calfun(Fm1 = function(u, bounds) pmin(exp(u), cap) - 1, dF = function(u, bounds) ifelse(exp(u) < cap, exp(u), 0), name = "capped raking")
wide <- c(.20, .10, .55, .15); worried <- c(.55, .15, .30)
f <- transform(d, region = factor(region), gender = factor(gender), worry = factor(worry))
total <- c(`(Intercept)` = n, gender2 = n * gender[2], region2 = n * wide[2], region3 = n * wide[3], region4 = n * wide[4], worry2 = n * worried[2], worry3 = n * worried[3])
fd <- svydesign(ids = ~1, weights = ~1, data = f)
w <- weights(calibrate(fd, ~gender + region + worry, total, calfun = capped, maxit = 500, epsilon = 1e-11))
ref$capped <- c(told(w), list(at_cap = sum(num(w) > cap - 1e-9)))
ref$uncapped <- told(weights(rake(even, list(~gender, ~region, ~worry), list(shares("gender", gender), shares("region", wide), shares("worry", worried)), control = tight)))

# Cases with no answer keep the share of the sample they had: a category of their own, with that share.
gone <- is.na(d$age) | d$id %% 37 == 0
g <- transform(d, region = ifelse(gone, 9, region))
kept <- mean(gone)
gd <- svydesign(ids = ~1, weights = ~1, data = g)
ref$unanswered <- told(weights(rake(gd, list(~gender, ~region), list(shares("gender", gender), data.frame(region = c(1:4, 9), Freq = n * c(region * (1 - kept), kept))), control = tight)))

write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "weighting_reference.json")
cat("Wrote weighting_reference.json:", length(ref), "sets of figures\n")
