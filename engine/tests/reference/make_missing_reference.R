# What mice makes of the gaps in ../data/gaps.csv, by its normal model
# (method "norm"), with more of score2 taken away where score1 is high. With
# 500 imputed data sets the figures move only in the third figure from one
# seed to another. It changes no reference made before it.
#
# Run from this folder:  Rscript make_missing_reference.R
suppressMessages({library(mice); library(jsonlite)})
d <- read.csv("../data/gaps.csv")[, c("score1", "score2", "income")]
d <- d[1:150, ]
d$score2[seq_len(150) %% 5 != 0 & d$score1 > 60] <- NA
d$income[seq_len(150) %% 4 == 1] <- NA
im <- mice(d, m = 500, method = "norm", maxit = 10, seed = 1, printFlag = FALSE)
pooled <- function(f) { p <- pool(f)$pooled; list(est = p$estimate, se = sqrt(p$t), df = p$df, fmi = p$fmi) }
write_json(list(gaps = colSums(is.na(d)), mean = pooled(with(im, lm(score2 ~ 1))), slopes = pooled(with(im, lm(score2 ~ score1 + income)))),
           "missing_reference.json", auto_unbox = TRUE, digits = 8, pretty = TRUE)
