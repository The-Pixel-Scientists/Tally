# engine/tests/reference

The figures the analyses are checked against, and the R script that worked them out.

- `make_reference.R`: makes the made-up data in `../data/` and runs each analysis on it in R, with the
  packages statisticians already trust for it (survey, car, lme4, survival, metafor and others, named at
  the top of the script).
- `reference.json`: what R gave, in full precision. The tests read it and compare.
- `make_design_reference.R` and `design_reference.json`: the same for the ways of handling weighted
  data (strata and clusters, clustered standard errors, fixed effects, weighted multinomial and
  ordinal models), which `../test_design.py` reads. This script reads the made-up data and never
  changes it, so run it on its own (`Rscript make_design_reference.R`) when one of those analyses is
  added. Its packages are named at its top (survey, sandwich, lmtest, VGAM, MASS, ordinal).
- `make_bayes_reference.R` and `bayes_reference.json`: the same for the Bayesian tests, from the
  BayesFactor package, which `../test_bayes.py` reads. It too only reads the made-up data
  (`Rscript make_bayes_reference.R`; `r-cran-bayesfactor` on Ubuntu or Debian).
- `make_weighting_reference.R` and `weighting_reference.json`: raking, post-stratification and capped
  weights (survey), which `../test_weighting.py` reads. Run on its own, like the design script.
- `make_market_reference.R` and `market_reference.json`: the choice models of the market research plugin,
  from `clogit` in R's survival package, which `../test_market_plugin.py` reads.
- `make_clustered_reference.R` and `clustered_reference.json`: mixed models of yes-or-no answers and
  counts (lme4, glmmTMB, and a likelihood written out for an effect that varies), which
  `../test_multilevel.py` reads. It also makes `../data/clustered.csv`. About four minutes.
- `make_r_files.R`: the files R saved that `../test_rfiles.py` opens (haven, bit64).
- `make_known_reference.R` and `known_reference.json`: standard errors when a weight was matched to
  figures that are known for certain (survey's `calibrate`, `rake` and `postStratify`), which
  `../test_known.py` reads. Run on its own, like the design script.
- `make_cfa_reference.R` and `cfa_reference.json`: confirmatory factor analysis (lavaan, and survey
  for strata and clusters), which `../test_confirm.py` reads. Run on its own, like the design script.
- `make_drivers_reference.R` and `drivers_reference.json`: R squared shared out among predictors, from
  its definition with `lm`, and jackknife standard errors (survey), which `../test_drivers.py` reads.
  Run on its own, like the design script.
- `make_effects_reference.R` and `effects_reference.json`: what each regression predicts across a
  measure, with its band (effects), and ranked distributions (`ecdf`), which `../test_every_chart.py`
  reads. Run on its own, like the design script.
- `make_missing_reference.R` and `missing_reference.json`: gaps filled 500 times over by `mice`, by its normal
  model, and pooled.
- `make_net_reference.R` and `net_reference.json`: net scores as means of 100, 0 and -100 (base R's `t.test` and
  `oneway.test`, and survey), which `../test_net.py` reads. Run on its own, like the design script.
- `make_predicted_reference.R` and `predicted_reference.json`: what the regressions say of each case (base R, MASS,
  survey and lme4), which `../test_predicted.py` reads. Run on its own, like the design script.
- `make_equivalence_reference.R` and `equivalence_reference.json`: the equivalence tests (base R's
  one-sided `t.test`, and survey with a weight on), which `../test_equivalence.py` reads. Run on its
  own, like the design script.
- `make_classes_reference.R` and `classes_reference.json`: latent class analysis (flexmix, and the
  likelihood written out and climbed with `optim` where flexmix has no form for it), which
  `../test_latent.py` reads. Run on its own, like the design script. It takes about three minutes.
- `make_r_sketches.py` and `r_sketches.json`: the R that Tally shows under a result, and what R printed
  when it ran it, which `../test_rsketch.py` holds to Tally's figures. Run with Python and the names of the
  analyses changed; needs R with the packages the lines name (survey, car, rstatix, lme4, psych and others).
- `make_syntax_reference.py` and `syntax_reference.json`: what PSPP, a free program that also reads
  SPSS syntax, makes of the same commands on the same made-up answers, which `../test_syntax.py`
  reads. Run with Python; needs `pspp` 2.0 (Ubuntu and Debian have it).

R is needed only to run the script again. The tests themselves, on GitHub and on your computer, read
`reference.json` and need no R.

## When to run the script

When an analysis is added, or when the made-up data must change. Not otherwise: the figures are R's,
and they do not go out of date.

1. Install R and the packages. On Ubuntu or Debian every one is in the system's own packages:
   `sudo apt-get install r-base` and then `r-cran-` followed by each name in lower case, for example
   `sudo apt-get install r-cran-survey r-cran-car r-cran-lme4 r-cran-nortest`. On Windows or a Mac,
   install R from r-project.org, then in R: `install.packages(c("survey", "car", ...))` with the names
   from the top of the script.
2. Add the new analysis to the script, storing its figures under a new name in `ref`.
3. From this folder: `Rscript make_reference.R`. It writes the data files and `reference.json`.
4. Add a test beside the others in `../` that runs the engine's analysis and compares each figure with
   `ref("<name>", ...)`.
5. Look at the diff of `reference.json` before committing it. Only the new analysis's figures should
   have changed. If others moved, the R version or a package differs from the one last used: say so in
   the pull request, and check the engine's tests still pass against the new figures.

## Watch out for

- The script sets a seed, so the data comes out the same each time on the same version of R. A new
  major version of R may draw different random numbers; the tests then need the data and the figures
  committed together, from one run.
- If the engine and R disagree, do not assume R is the one that is right, or the engine. Find out which
  default differs (a correction, a divisor, how ties are ranked) and write it beside the test.
