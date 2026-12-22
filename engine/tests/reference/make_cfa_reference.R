# Makes cfa_reference.json: confirmatory factor analysis as R's lavaan works
# it out, and with strata and clusters, lavaan's model with the survey
# package's covariance. The tests in ../test_confirm.py compare Tally with
# these.
#
# It reads ../data/study.csv and changes no data:
#     Rscript make_cfa_reference.R
# Needs R with: lavaan survey jsonlite. Takes about five minutes.

suppressPackageStartupMessages({ library(jsonlite); library(lavaan); library(survey) })
options(digits = 15, survey.lonely.psu = "adjust")
ref <- list()
num <- function(x) unname(as.numeric(x))
d <- read.csv("../data/study.csv")
FIT <- c("chisq", "df", "pvalue", "baseline.chisq", "baseline.df", "cfi", "tli", "rmsea", "rmsea.ci.lower", "rmsea.ci.upper", "rmsea.pvalue", "srmr", "aic", "bic", "logl", "npar", "ntotal")
ROBUST <- c("chisq.scaled", "pvalue.scaled", "chisq.scaling.factor", "cfi.robust", "tli.robust", "rmsea.robust", "rmsea.ci.lower.robust", "rmsea.ci.upper.robust", "rmsea.pvalue.robust")
# Started again from its own answer, so the optimiser's last steps are small ones.
fit <- function(model, ..., from = model) { f <- cfa(from, d, ...); for (i in 1:4) f <- cfa(model, d, start = f, ...); f }
rows <- function(t) lapply(seq_len(nrow(t)), function(i) as.list(t[i, ]))
told <- function(f, fits = FIT) {
  p <- parameterEstimates(f)[, c("lhs", "op", "rhs", "est", "se", "z", "pvalue")]
  s <- standardizedSolution(f)[, c("est.std", "se", "ci.lower", "ci.upper")]
  names(s) <- c("std", "std_se", "std_lo", "std_hi")
  list(fit = as.list(fitMeasures(f, fits)), rows = rows(cbind(p, s)))
}
three <- "A =~ q1 + q2 + q3\nB =~ q4 + q5 + q6\nC =~ score1 + score2 + score3"
one <- "A =~ q1 + q2 + q3 + q4 + q5 + q6"
# These six items are really two sets of three, so one factor has two answers
# where no small step helps: one on q1 to q3, one on q4 to q6. The second has
# the higher likelihood. lavaan's own start leads to the first, so begin near
# the second.
near <- "A =~ q1 + start(0.9)*q2 + start(0.7)*q3 + start(4)*q4 + start(3.6)*q5 + start(3)*q6\nA ~~ start(0.05)*A"

ref$three <- told(fit(three))
ref$one <- told(fit(one, from = near))
ref$cross <- told(fit("A =~ q1 + q2 + q3 + q4\nB =~ q4 + q5 + q6\nq2 ~~ q3"))
ref$apart <- told(fit(three, orthogonal = TRUE))
ref$three_robust <- told(fit(three, estimator = "MLR"), c(FIT, ROBUST))
ref$one_robust <- told(fit(one, from = near, estimator = "MLR"), c(FIT, ROBUST))
ref$weighted <- told(fit(one, from = near, estimator = "MLR", sampling.weights = "wt"), c(FIT, ROBUST))

mi <- modindices(fit(one, from = near)); mi <- mi[order(-mi$mi), ][1:8, c("lhs", "op", "rhs", "mi", "epc", "sepc.all")]
ref$mi_one <- rows(mi)
two <- modindices(fit("A =~ q1 + q2 + q3 + q4\nB =~ q5 + q6")); two <- two[order(-two$mi), ][1:8, c("lhs", "op", "rhs", "mi", "epc", "sepc.all")]
ref$mi_two <- rows(two)

f <- fit(three)
ref$scores <- unname(lapply(1:10, function(i) num(lavPredict(f)[i, ])))
ref$residual <- list(first = num(lavResiduals(f, type = "cor.bentler")$cov["q1", "q4"]), last = num(lavResiduals(f, type = "cor.bentler")$cov["q6", "score3"]))

# Strata and clusters: the sandwich with the covariance the survey package gives the totals of the cases' scores.
used <- complete.cases(d[, paste0("q", 1:6)])
weighted <- fit(one, from = near, estimator = "MLR", sampling.weights = "wt")
w1 <- d$wt[used] * sum(used) / sum(d$wt[used])
X <- as.matrix(d[used, paste0("q", 1:6)]); Y <- sweep(X, 2, colSums(X * w1) / sum(w1))
P <- solve(fitted(weighted)$cov); D <- lavInspect(weighted, "delta"); YP <- Y %*% P
# Each case's score for each parameter, from the change in the model's covariances the parameter makes.
score <- sapply(seq_len(ncol(D)), function(a) { S <- matrix(0, 6, 6); S[lower.tri(S, TRUE)] <- D[, a]; S <- S + t(S) - diag(diag(S)); (rowSums((YP %*% S) * YP) - sum(P * S)) / 2 })
plain <- matrix(0, nrow(d), ncol(score)); plain[used, ] <- score
w <- d$wt; w[used] <- d$wt[used] * sum(used) / sum(d$wt[used])
des <- svydesign(ids = ~clinic, strata = ~region, weights = ~w, data = cbind(d, w = w, setNames(as.data.frame(plain), paste0("s", seq_len(ncol(score))))), nest = TRUE)
meat <- vcov(svytotal(as.formula(paste("~", paste0("s", seq_len(ncol(score)), collapse = "+"))), des))
bread <- solve(lavInspect(weighted, "information.observed") * sum(used))
ref$design <- list(se = num(sqrt(diag(bread %*% meat %*% bread))), names = names(coef(weighted)))

# Cases that skipped some items, counted for what they did answer. The gaps
# are made by rule, some of them by another answer, so test_confirm.py can
# make the same ones.
whole <- d
d$q2[d$id %% 5 == 0] <- NA
d$q5[d$q1 >= 4 & d$id %% 3 == 0] <- NA
d$score1[d$age > 50 & d$id %% 2 == 0] <- NA
d$q6[d$id %% 7 == 1] <- NA
GAPS <- c(FIT, "cfi.robust", "tli.robust", "rmsea.robust", "rmsea.ci.lower.robust", "rmsea.ci.upper.robust", "rmsea.pvalue.robust", "srmr_bentler_nomean", "unrestricted.logl")
fiml <- function(model, ...) fit(model, ..., missing = "fiml")
ref$gaps <- told(fiml(three), GAPS)
ref$gaps_robust <- told(fiml(three, estimator = "MLR"), c(GAPS, ROBUST, "baseline.chisq.scaling.factor"))
ref$gaps_one <- told(fiml(one, from = near), GAPS)
ref$gaps_one_robust <- told(fiml(one, from = near, estimator = "MLR"), c(GAPS, ROBUST, "baseline.chisq.scaling.factor"))
ref$gaps_weighted <- told(fiml(one, from = near, estimator = "MLR", sampling.weights = "wt"), c(GAPS, ROBUST, "baseline.chisq.scaling.factor"))
g <- fiml(three, information = "expected")
mi <- modindices(g); mi <- mi[order(-mi$mi), ][1:8, c("lhs", "op", "rhs", "mi", "epc", "sepc.all")]
ref$gaps_mi <- rows(mi)
ref$gaps_scores <- unname(lapply(1:10, function(i) num(lavPredict(fiml(three))[i, ])))
gappy <- d
d <- whole

# The same model in each region: its own figures, then the same loadings, then
# the same starting points too.
two <- "A =~ q1 + q2 + q3\nB =~ q4 + q5 + q6"
LEVELS <- list(form = character(0), loadings = "loadings", starts = c("loadings", "intercepts"))
WANT <- c("chisq", "df", "cfi", "tli", "rmsea", "rmsea.ci.lower", "rmsea.ci.upper", "srmr", "logl", "npar", "aic", "bic")
ACROSS <- c("chisq.scaling.factor", "cfi.robust", "tli.robust", "rmsea.robust", "rmsea.ci.lower.robust", "rmsea.ci.upper.robust")
across <- function(...) {
  fits <- lapply(LEVELS, function(e) fit(two, group = "region", group.equal = e, ...))
  has <- names(fitMeasures(fits[[1]]))
  steps <- lavTestLRT(fits[[1]], fits[[2]], fits[[3]])
  middles <- parameterEstimates(fits[[3]]); middles <- middles[middles$op == "~1" & middles$lhs %in% c("A", "B") & middles$group > 1, c("lhs", "group", "est", "se")]
  list(fits = lapply(fits, function(f) as.list(fitMeasures(f, intersect(c(WANT, ACROSS), has)))),
       steps = rows(data.frame(chi = steps[["Chisq diff"]][2:3], df = steps[["Df diff"]][2:3], p = steps[["Pr(>Chisq)"]][2:3])),
       middles = rows(middles), regions = as.character(lavInspect(fits[[1]], "group.label")))
}
ref$groups <- across()
ref$groups_robust <- across(estimator = "MLR")
d <- gappy
ref$groups_gaps <- across(missing = "fiml")
ref$groups_gaps_robust <- across(missing = "fiml", estimator = "MLR")
d <- whole
# What one item asks: its loading (or starting point) let go in all four regions at once.
let_go <- function(equal, op) {
  f <- fit(two, group = "region", group.equal = equal); t <- parTable(f); same <- t[t$op == "==", ]
  sapply(paste0("q", 1:6), function(q) {
    labels <- t$plabel[t$op == op & (if (op == "=~") t$rhs == q else t$lhs == q) & t$group > 0]
    which <- which(same$lhs %in% labels | same$rhs %in% labels)
    if (!length(which)) return(NA)
    lavTestScore(f, release = which)$test$X2
  })
}
ref$let_go <- list(loadings = as.list(let_go("loadings", "=~")), starts = as.list(let_go(c("loadings", "intercepts"), "~1")))

# Answers in a few steps: q1 to q3 in three, q4 and q5 in two, q6 in four.
in_steps <- function(d) {
  for (q in c("q1", "q2", "q3")) d[[q]] <- cut(d[[q]], c(-Inf, 2, 3, Inf), labels = FALSE)
  for (q in c("q4", "q5")) d[[q]] <- 1 * (d[[q]] > 3)
  d$q6 <- pmin(d$q6, 4)
  d
}
STEPS <- c("chisq", "df", "chisq.scaled", "chisq.scaling.factor", "baseline.chisq", "baseline.chisq.scaled", "srmr", "ntotal", ACROSS[-1], "rmsea.pvalue.robust")
stepped <- function(model, ...) {
  f <- cfa(model, d, ordered = TRUE, ...); for (i in 1:4) f <- cfa(model, d, ordered = TRUE, start = f, ...)
  p <- parameterEstimates(f); s <- standardizedSolution(f); keep <- p$op == "=~" | (p$op == "~~" & p$lhs %in% c("A", "B"))
  cuts <- p[p$op == "|", ]
  noise <- diag(lavInspect(f, "gamma"))
  list(fit = as.list(fitMeasures(f, STEPS)), rows = rows(data.frame(p[keep, c("lhs", "op", "rhs", "est", "se")], std = s$est.std[keep], std_se = s$se[keep])),
       correlations = num(lavInspect(f, "sampstat")$cov[lower.tri(diag(6))]), noise = num(noise[grepl("~~", names(noise))]),
       cuts = rows(cuts[, c("lhs", "est")]), scores = unname(lapply(1:10, function(i) num(lavPredict(f)[i, ]))))
}
d <- in_steps(whole)
ref$steps <- stepped(two)
ref$steps_one <- stepped(one)
ref$steps_weighted <- stepped(two, sampling.weights = "wt")
ref$steps_gaps <- { d <- in_steps(gappy); stepped(two, missing = "pairwise") }
# Two answers each way, and nobody in one of the four cells.
bare <- data.frame(a = rep(c(0, 0, 1), c(30, 25, 45)), b = rep(c(0, 1, 1), c(30, 25, 45)))
ref$bare <- num(lavCor(bare, ordered = c("a", "b"))[1, 2])

write(toJSON(ref, auto_unbox = TRUE, digits = NA, pretty = TRUE, na = "null"), "cfa_reference.json")
cat("Wrote cfa_reference.json:", length(ref), "sets of figures\n")
