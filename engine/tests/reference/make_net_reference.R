# Makes net_reference.json: net scores, for ../test_net.py.
#
# It reads ../data/study.csv and changes no data:
#     Rscript make_net_reference.R
# Needs R with: survey jsonlite.
#
# A net score is the mean of 100 for a high answer, -100 for a low one and
# nought for the rest, so R's t.test, oneway.test, svymean and regTermTest
# give its interval and the test between groups.

suppressPackageStartupMessages({ library(jsonlite); library(survey) })
options(digits = 15, survey.lonely.psu = "adjust")
d <- read.csv("../data/study.csv")
num <- function(x) unname(as.numeric(x))
asked <- c("q1", "q2", "q3", "q4")
for (q in asked) d[[paste0("net_", q)]] <- 100 * (d[[q]] >= 4) - 100 * (d[[q]] <= 2)
d$net_ends <- 100 * (d$q1 == 5) - 100 * (d$q1 == 1)
of_t <- function(x) { t <- t.test(x); list(net = num(t$estimate), lo = t$conf.int[1], hi = t$conf.int[2]) }

plain <- lapply(paste0("net_", asked), function(s) {
  w <- oneway.test(as.formula(paste(s, "~ region")), d)
  c(of_t(na.omit(d[[s]])), list(groups = unname(lapply(split(na.omit(d[c(s, "region")]), ~region), function(g) of_t(g[[s]]))),
    F = num(w$statistic), df2 = num(w$parameter[2]), p = w$p.value))
})
of_design <- function(design, by) lapply(paste0("net_", asked), function(s) {
  answered <- subset(design, !is.na(get(s))); use <- subset(answered, !is.na(get(by)))
  one <- function(part) { m <- svymean(as.formula(paste0("~", s)), part); ci <- confint(m, df = degf(part)); list(net = num(coef(m)), lo = ci[1], hi = ci[2]) }
  use <- update(use, group = factor(get(by)))
  t <- regTermTest(svyglm(as.formula(paste(s, "~ group")), use), ~group)
  c(one(answered), list(groups = lapply(levels(use$variables$group), function(g) one(subset(use, group == g))), F = num(t$Ftest), df2 = num(t$ddf), p = num(t$p)))
})
ref <- list(plain = plain, ends = of_t(na.omit(d$net_ends)),
  weighted = of_design(svydesign(ids = ~1, weights = ~wt, data = subset(d, !is.na(wt))), "worry"),
  design = of_design(svydesign(ids = ~clinic, strata = ~region, weights = ~wt, data = d, nest = TRUE), "gender"))
write(toJSON(ref, digits = NA, auto_unbox = TRUE, pretty = TRUE), "net_reference.json")
