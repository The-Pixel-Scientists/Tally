# Makes ../data/maxdiff.csv and ../data/conjoint.csv (made-up answers) and
# market_reference.json: the choice models of the market research plugin, for
# ../test_market_plugin.py.
#
#     Rscript make_market_reference.R
# Needs R with: survival jsonlite.
#
# The sandwich in survival adds up each person's part without the
# people / (people - 1) the plugin applies, so it is applied here.

suppressPackageStartupMessages({ library(survival); library(jsonlite) })
options(digits = 15)
set.seed(20261224)
gumbel <- function(n) -log(-log(runif(n)))

# MaxDiff: 120 people, 8 questions of 4 items out of 9, a person to a row.
n <- 120; asked <- 8; each <- 4
items <- c("Price", "Taste", "Brand", "Organic", "Local", "Packaging", "Calories", "Protein", "Size")
u <- c(1.1, 1.4, 0.1, -0.4, 0.2, -1.2, 0.3, 0.0, -0.6)
wt <- round(runif(n, 0.4, 2.2), 3)
wide <- data.frame(id = 1:n, wt = wt); stacked <- list(); s <- 0
for (i in 1:n) { own <- u + rnorm(length(u), 0, 0.7)
  for (q in 1:asked) {
    shown <- sample(length(u), each)
    best <- shown[which.max(own[shown] + gumbel(each))]
    rest <- setdiff(shown, best)
    worst <- rest[which.max(-own[rest] + gumbel(each - 1))]
    if (i == 7 && q == 3) worst <- NA                            # one question left half done
    wide[i, paste0("q", q, "_", 1:each)] <- shown
    wide[i, paste0("q", q, "_best")] <- best; wide[i, paste0("q", q, "_worst")] <- worst
    if (is.na(worst)) next
    s <- s + 1; stacked[[length(stacked) + 1]] <- data.frame(id = i, set = s, item = shown, sign = 1, y = as.integer(shown == best), wt = wt[i])
    s <- s + 1; stacked[[length(stacked) + 1]] <- data.frame(id = i, set = s, item = rest, sign = -1, y = as.integer(rest == worst), wt = wt[i])
  } }
write.csv(wide, "../data/maxdiff.csv", row.names = FALSE, na = "")
long <- do.call(rbind, stacked)
for (j in 2:9) long[[paste0("i", j)]] <- long$sign * (long$item == j)
terms <- paste0("i", 2:9, collapse = " + ")
md <- function(weighted) {
  f <- as.formula(paste("y ~", terms, "+ strata(set) + cluster(id)"))
  m <- if (weighted) clogit(f, long, weights = wt, method = "efron") else clogit(f, long, method = "efron")
  centre <- diag(9)[, -1] - 1 / 9
  v <- vcov(m) * 120 / 119
  worth <- drop(centre %*% coef(m)); cov <- centre %*% v %*% t(centre)
  p <- exp(worth) / sum(exp(worth))
  odds <- t(sapply(1:9, function(i) { g <- -p / (1 - p[i]); g[i] <- 1; se <- sqrt(drop(g %*% cov %*% g)); plogis(qlogis(p[i]) + c(-1, 1) * qnorm(0.975) * se) }))
  list(u = worth, se = sqrt(diag(cov)), share = 100 * p, low = 100 * odds[, 1], high = 100 * odds[, 2])
}

# Conjoint: 100 people, 6 questions of 3 options and none of these, an option to a row.
n <- 100; rows <- list(); wt <- round(runif(n, 0.4, 2.2), 3)
for (i in 1:n) for (q in 1:6) {
  brand <- sample(3, 3, TRUE); size <- sample(2, 3, TRUE); price <- sample(c(2, 2.5, 3, 4), 3, TRUE)
  eta <- c(c(0.6, 0, -0.5)[brand] + c(-0.3, 0.3)[size] - 0.8 * (price - 2.8), -0.4) + gumbel(4)
  rows[[length(rows) + 1]] <- data.frame(id = i, question = q, option = 1:4, chosen = as.integer(1:4 == which.max(eta)), brand = c(brand, NA), size = c(size, NA), price = c(price, NA), wt = wt[i])
}
cj <- do.call(rbind, rows)
write.csv(cj, "../data/conjoint.csv", row.names = FALSE, na = "")
none <- is.na(cj$brand)
part <- function(x, level, last) ifelse(none, 0, (x == level) - (x == last))
cj$b1 <- part(cj$brand, 1, 3); cj$b2 <- part(cj$brand, 2, 3); cj$s1 <- part(cj$size, 1, 2)
cj$p <- ifelse(none, 0, cj$price - mean(cj$price, na.rm = TRUE)); cj$none <- as.integer(none)
cj$set <- cj$id * 10 + cj$question
conj <- function(weighted) {
  f <- chosen ~ b1 + b2 + s1 + p + none + strata(set) + cluster(id)
  m <- if (weighted) clogit(f, cj, weights = wt, method = "efron") else clogit(f, cj, method = "efron")
  v <- vcov(m) * n / (n - 1); b <- coef(m)
  full <- rbind(c(1, 0, 0, 0, 0), c(0, 1, 0, 0, 0), c(-1, -1, 0, 0, 0), c(0, 0, 1, 0, 0), c(0, 0, -1, 0, 0), c(0, 0, 0, 0, 1))
  worth <- drop(full %*% b); se <- sqrt(diag(full %*% v %*% t(full)))
  money <- t(sapply(1:5, function(i) { g <- -full[i, ] / b[4]; g[4] <- worth[i] / b[4]^2; c(-worth[i] / b[4], sqrt(drop(g %*% v %*% g))) }))
  gaps <- c(diff(range(worth[1:3])), diff(range(worth[4:5])), abs(b[4]) * 2)
  list(worth = worth, se = se, slope = unname(b[4]), slope_se = sqrt(v[4, 4]), money = money[, 1], money_se = money[, 2], importance = unname(100 * gaps / sum(gaps)), loglik = m$loglik[2], chance = m$loglik[1])
}

write_json(list(maxdiff = list(plain = md(FALSE), weighted = md(TRUE)), conjoint = list(plain = conj(FALSE), weighted = conj(TRUE))), "market_reference.json", auto_unbox = TRUE, digits = 12, pretty = TRUE)
