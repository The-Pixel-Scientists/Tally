# Makes paths_reference.json: path models as R's lavaan works them out. The
# tests in ../test_pathways.py compare Tally with these.
#
# It reads ../data/study.csv and changes no data:
#     Rscript make_paths_reference.R
# Needs R with: lavaan jsonlite. Takes about a minute.

suppressPackageStartupMessages({ library(jsonlite); library(lavaan) })
options(digits = 15)
ref <- list()
num <- function(x) unname(as.numeric(x))
d <- read.csv("../data/study.csv")
FIT <- c("chisq", "df", "pvalue", "baseline.chisq", "baseline.df", "cfi", "tli", "rmsea", "rmsea.ci.lower", "rmsea.ci.upper", "rmsea.pvalue", "srmr", "aic", "bic", "logl", "npar", "ntotal")
ROBUST <- c("chisq.scaled", "pvalue.scaled", "chisq.scaling.factor", "cfi.robust", "tli.robust", "rmsea.robust", "rmsea.ci.lower.robust", "rmsea.ci.upper.robust", "rmsea.pvalue.robust")
# What nothing leads to is an answer like the rest (fixed.x), and only the covariances written in a model are free.
# Started again from its own answer, so the optimiser's last steps are small ones.
fit <- function(model, ...) { go <- function(...) sem(model, d, fixed.x = FALSE, auto.cov.lv.x = FALSE, auto.cov.y = FALSE, ...); f <- go(...); for (i in 1:4) f <- go(start = f, ...); f }
rows <- function(t) lapply(seq_len(nrow(t)), function(i) as.list(t[i, ]))
told <- function(f, fits = FIT) {
  p <- parameterEstimates(f)[, c("lhs", "op", "rhs", "est", "se")]
  s <- standardizedSolution(f)
  at <- match(paste(p$lhs, p$op, p$rhs), paste(s$lhs, s$op, s$rhs))
  p <- cbind(p, std = s$est.std[at], std_se = s$se[at])
  list(fit = as.list(fitMeasures(f, fits)), rows = rows(p[p$op != "~1", ]))
}

# Variables used as they are: a chain of three with two beginnings.
chain <- "score1 ~ age + q1\nscore2 ~ score1 + age\nscore3 ~ score2\nage ~~ q1"
# Two factors, a variable that leads to both, and one that all three lead to; two items' errors go together.
whole <- "A =~ q1 + q2 + q3\nB =~ q4 + q5 + q6\nB ~ A + age\nscore1 ~ B + age\nscore2 ~ B\nA ~~ age\nscore1 ~~ score2\nq2 ~~ q5"
ref$chain <- told(fit(chain))
ref$chain_robust <- told(fit(chain, estimator = "MLR"), c(FIT, ROBUST))
ref$whole <- told(fit(whole))
ref$whole_robust <- told(fit(whole, estimator = "MLR"), c(FIT, ROBUST))
ref$whole_weighted <- told(fit(whole, estimator = "MLR", sampling.weights = "wt"), c(FIT, ROBUST))

mi <- function(f) { m <- modindices(f); m <- m[order(-m$mi), c("lhs", "op", "rhs", "mi", "epc", "sepc.all")]; rows(m[m$mi > 0.01, ]) }
ref$mi_chain <- mi(fit(chain)); ref$mi_whole <- mi(fit(whole))

# The indirect and total effects, with the errors lavaan gives a product of paths.
named <- sub("score1 ~ B + age", "score1 ~ b*B + c*age", sub("B ~ A + age", "B ~ a*A + g*age", whole, fixed = TRUE), fixed = TRUE)
f <- fit(paste0(named, "\nthrough := g*b\ntotal := g*b + c\nfrom_A := a*b"), estimator = "MLR")
e <- parameterEstimates(f); ref$effects <- rows(e[e$op == ":=", c("lhs", "est", "se")])
p <- c("a", "g", "b", "c"); V <- vcov(f)[p, p]; set.seed(1)
draw <- matrix(rnorm(4e6), ncol = 4) %*% chol(V); draw <- sweep(draw, 2, coef(f)[p], "+"); colnames(draw) <- p
ref$middle <- list(through = num(quantile(draw[, "g"] * draw[, "b"], c(0.025, 0.975))), from_A = num(quantile(draw[, "a"] * draw[, "b"], c(0.025, 0.975))))

# Cases that skipped some answers, by rules test_pathways.py can follow.
d$q2[d$id %% 5 == 0] <- NA
d$q5[d$q1 >= 4 & d$id %% 3 == 0] <- NA
d$score1[d$age > 50 & d$id %% 2 == 0] <- NA
d$age[d$id %% 7 == 1] <- NA
ref$gaps <- told(fit(whole, missing = "fiml", estimator = "MLR"), c(FIT, ROBUST))
write_json(ref, "paths_reference.json", auto_unbox = TRUE, digits = 15, pretty = FALSE)
