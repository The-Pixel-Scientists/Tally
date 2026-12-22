# Makes known_reference.json: standard errors when a weight was matched to
# population figures that are known for certain (#296), as R's survey package
# works them out. The tests in ../test_known.py compare Tally with these.
#
# It reads ../data/study.csv and changes no data:
#     Rscript make_known_reference.R
# Needs R with: survey jsonlite. Made with survey 4.2.1.
#
# calibrate(calfun = "raking") finds the same weights as rake(), and measures
# the spread of what is left after a regression on the margins, each case
# weighted as it was before the raking. rake() leaves the starting weights
# out of that regression, so the two part company when cases do not start
# equal. Tally follows calibrate. Where they start equal, both are given.

suppressPackageStartupMessages({ library(jsonlite); library(survey) })
options(digits = 15, survey.lonely.psu = "adjust")
num <- function(x) unname(as.numeric(x))
d <- read.csv("../data/study.csv")
d <- transform(d, gender = factor(gender), region = factor(region), worry = factor(worry), satisfied = as.numeric(satisfied))
gender <- c(.60, .40); region <- c(.40, .30, .10, .20); worry <- c(.20, .30, .50)

raked <- function(design, margins) {
  n <- sum(weights(design))
  total <- c(`(Intercept)` = n, unlist(lapply(names(margins), function(v) setNames(n * margins[[v]][-1], paste0(v, seq_along(margins[[v]])[-1])))))
  calibrate(design, reformulate(names(margins)), total, calfun = "raking", maxit = 2000, epsilon = 1e-12)
}
told <- function(x) {
  mean_of <- function(f, des) { m <- svymean(f, des, na.rm = TRUE); list(at = num(m), se = num(SE(m))) }
  fit <- svyglm(score1 ~ q1 + gender, x)
  chi <- svychisq(~worry + satisfied, x)
  list(score = mean_of(~score1, x), worry = mean_of(~worry, x), gender = mean_of(~gender, x),
       part = mean_of(~score1, subset(x, region == "2" & age > 40)),
       south = mean_of(~worry, subset(x, region == "2")),
       slope = list(at = num(coef(fit)[2:3]), se = num(SE(fit)[2:3])), chi = list(F = num(chi$statistic), p = num(chi$p.value)))
}
even <- svydesign(ids = ~1, weights = ~1, data = d)
drawn <- svydesign(ids = ~1, weights = ~wt, data = d)
clustered <- svydesign(ids = ~clinic, strata = ~region, weights = ~wt, data = d, nest = TRUE)
two <- list(gender = gender, region = region)
shares <- function(name, p) setNames(data.frame(factor(seq_along(p)), nrow(d) * p), c(name, "Freq"))
cells <- expand.grid(region = factor(1:4), gender = factor(1:2))
cells$Freq <- sum(d$wt) * c(.10, .15, .12, .13, .18, .12, .11, .09)

ref <- list(
  even = told(raked(even, two)),
  even_by_rake = told(rake(even, list(~gender, ~region), list(shares("gender", gender), shares("region", region)), control = list(maxit = 2000, epsilon = 1e-10))),
  drawn = told(raked(drawn, list(gender = gender, worry = worry))),
  clustered = told(raked(clustered, list(gender = gender, worry = worry))),
  cells = told(postStratify(drawn, ~gender + region, cells[, c("gender", "region", "Freq")])))
write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "known_reference.json")
cat("Wrote known_reference.json:", length(ref), "sets of figures\n")
