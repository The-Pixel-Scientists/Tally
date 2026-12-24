# Makes predicted_reference.json: what the regressions say of each case, and
# by how much that is out, for ../test_predicted.py.
#
# It reads ../data/study.csv and changes no data:
#     Rscript make_predicted_reference.R
# Needs R with: lme4 MASS survey jsonlite.

suppressPackageStartupMessages({ library(jsonlite); library(survey); library(lme4) })
options(digits = 15)
d <- read.csv("../data/study.csv")
d$row <- seq_len(nrow(d))
d$regionf <- factor(d$region); d$genderf <- factor(d$gender); d$clinicf <- factor(d$clinic)
some <- function(names) d[complete.cases(d[names]), ]
# Thirty cases spread over the file, by their place in it, and how many the model used.
of <- function(data, ...) {
  at <- round(seq(1, nrow(data), length.out = 30))
  c(list(n = nrow(data), row = data$row[at] - 1), lapply(list(...), function(x) unname(as.numeric(x))[at]))
}
both <- function(data, fit, y) { p <- fitted(fit); of(data, Predicted = p, Residual = y - p) }

a <- some(c("score1", "age", "genderf"))
ls <- lm(score1 ~ age + genderf, a)
b <- some(c("satisfied", "age", "regionf"))
logit <- glm(satisfied ~ age + regionf, binomial, b, epsilon = 1e-14, maxit = 100)
v <- some(c("visits", "age", "genderf"))
pois <- glm(visits ~ age + genderf, poisson, v, epsilon = 1e-14, maxit = 100)
nb <- MASS::glm.nb(visits ~ age + genderf, v, control = glm.control(epsilon = 1e-10, maxit = 200))
rate <- glm(visits ~ genderf + offset(log(age)), poisson, v, epsilon = 1e-14, maxit = 100)
m <- some(c("score1", "age", "genderf", "clinic"))
tight <- lmerControl(optimizer = "bobyqa", optCtrl = list(rhoend = 1e-10), calc.derivs = FALSE)
one <- lmer(score1 ~ age + genderf + (1 | clinic), m, control = tight)
two <- suppressMessages(lmer(score2 ~ age + (age | clinic), some(c("score2", "age", "clinic")), control = tight))

ref <- list(
  linear = of(a, Predicted = fitted(ls), Residual = resid(ls), Std_residual = rstandard(ls), Cooks_distance = cooks.distance(ls)),
  weighted = both(a, svyglm(score1 ~ age + genderf, svydesign(ids = ~1, weights = ~wt, data = a)), a$score1),
  fixed = both(m, lm(score1 ~ age + genderf + clinicf, m), m$score1),
  logistic = both(b, logit, b$satisfied),
  poisson = both(v, pois, v$visits),
  rate = both(v, rate, v$visits),
  negbin = both(v, nb, v$visits),
  mixed = both(m, one, m$score1),
  mixed_slope = both(some(c("score2", "age", "clinic")), two, some(c("score2", "age", "clinic"))$score2)
)
write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE), "predicted_reference.json")
