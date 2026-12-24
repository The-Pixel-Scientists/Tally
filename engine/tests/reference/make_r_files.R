# Makes the files R saved for ../test_rfiles.py: made-up answers of every kind
# a data frame holds, on its own and beside other objects.
#
#     Rscript make_r_files.R
# Needs R with: haven bit64 jsonlite.

suppressPackageStartupMessages(library(haven))
n <- 12
d <- data.frame(
  id = 1:n, age = c(NA, 23:33), income = c(seq(18000, 27500, by = 950), NA) + 0.5,
  sex = factor(rep(c("Woman", "Man", NA), 4), levels = c("Woman", "Man")),
  agree = factor(rep(c("Neither", "Agree", "Disagree"), 4), levels = c("Disagree", "Neither", "Agree"), ordered = TRUE),
  town = rep(c("\u00c5lesund", "Leeds", NA, "York"), 3), voted = rep(c(TRUE, FALSE, NA), 4),
  born = as.Date("1999-12-30") + 1:n, at = as.POSIXct("2026-07-01 09:30:00", tz = "Europe/London") + 3600 * (1:n), stringsAsFactors = FALSE)
attr(d$age, "label") <- "Age in years"
d$trust <- labelled_spss(rep(c(1, 2, 3, 9), 3), labels = c(Low = 1, High = 3, Refused = 9), na_values = 9, label = "Trust")
d$score <- labelled_spss(c(1:10, 97, 98), labels = c("Not asked" = 97), na_range = c(97, Inf))
d$took <- as.difftime(1:n / 2, units = "mins")
d$long <- bit64::as.integer64("9007199254740993") + 1:n
d$began <- as.POSIXlt("2025-03-04 05:06:07", tz = "UTC") + 1:n
d$seen <- I(lapply(1:n, function(i) c("TV", "Web", "Poster")[seq_len(i %% 4)]))
d$at_place <- matrix(1:(2 * n) / 4, n, dimnames = list(NULL, c("x", "y")))
d$shape <- lapply(1:n, function(i) matrix(0, 2, 2))
saveRDS(d, "../data/answers.rds")

towns <- data.frame(people = c(120, 85, 40), row.names = c("Leeds", "York", "Hull"))
add <- compiler::cmpfun(function(x, ...) { for (i in 1:3) x <- x + i; if (x > 2) y ~ x else switch(x, a = 1, b = function(z) z * 2) })
place <- new.env(); assign("add", add, place)
model <- lm(people ~ 1, towns)
whole <- 1:10; words <- as.character(1:5)
counts <- data.frame(n = 1:5); counts$as_words <- as.character(counts$n)     # both kept in short (ALTREP)
survey <- list(call = quote(f(x)), variables = data.frame(q1 = c(1, 2)))
save(add, towns, place, model, whole, words, counts, survey, file = "../data/workspace.RData", compress = "xz")
