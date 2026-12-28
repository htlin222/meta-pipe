library(meta)

# Subgroup analysis by a categorical study-level column of the effect-size data.
# Meta-regression is in 12_meta_regression.R (standalone; reads the covariates planned in the protocol).
# The subgroup models inherit REML and Hartung-Knapp from 03_models.R.
subgroup_column <- "design"   # adapt: a column of cont_es / bin_es

if (exists("cont_es") && subgroup_column %in% names(cont_es)) {
  cont_subgroup <- update(cont_model, subgroup = cont_es[[subgroup_column]], subgroup.name = subgroup_column)
}
if (exists("bin_es") && subgroup_column %in% names(bin_es)) {
  bin_subgroup <- update(bin_model, subgroup = bin_es[[subgroup_column]], subgroup.name = subgroup_column)
}
