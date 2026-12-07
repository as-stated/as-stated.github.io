import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace CopulaInversion

noncomputable section

def marginal (x : ℝ) : ℝ := if x < 0 then 0 else if x < 1 then 1/2 else 1
def joint (x y : ℝ) : ℝ := if min x y < 0 then 0 else if min x y < 1 then 1/2 else 1
def copula (u v : ℝ) := min u v
def quantile (u : ℝ) : ℝ := sInf {x : ℝ | u ≤ marginal x}

lemma cdf_monotone : Monotone marginal := by
  intro x y h
  unfold marginal
  by_cases hx : x < 0 <;> by_cases hx1 : x < 1 <;> by_cases hy : y < 0 <;> by_cases hy1 : y < 1 <;>
    simp [hx,hx1,hy,hy1] <;> linarith

theorem discrete_marginal_breaks_copula_inversion :
    (∀ x y, joint x y = copula (marginal x) (marginal y)) ∧
    (∀ u ∈ Set.Icc (0 : ℝ) 1, copula u 1 = u ∧ copula 1 u = u ∧ copula u 0 = 0 ∧ copula 0 u = 0) ∧
    (∀ a b c d : ℝ, a ≤ b → c ≤ d →
      0 ≤ copula b d - copula a d - copula b c + copula a c) ∧
    quantile (1/4) = 0 ∧
    joint (quantile (1/4)) (quantile (1/4)) ≠ copula (1/4) (1/4) := by
  have hq : quantile (1/4) = 0 := by
    have hs : {x : ℝ | 1/4 ≤ marginal x} = Set.Ici 0 := by
      ext x
      change (1/4 ≤ marginal x) ↔ 0 ≤ x
      unfold marginal
      split <;> rename_i hx
      · norm_num
        linarith
      split <;> norm_num <;> linarith
    rw [quantile,hs,csInf_Ici]
  refine ⟨?_,?_,?_,hq,?_⟩
  · intro x y
    rcases le_total x y with h | h
    · rw [show joint x y = marginal (min x y) by rfl, min_eq_left h, copula, min_eq_left (cdf_monotone h)]
    · rw [show joint x y = marginal (min x y) by rfl, min_eq_right h, copula, min_eq_right (cdf_monotone h)]
  · intro u hu
    simp [copula,min_eq_left hu.2,min_eq_right hu.2,min_eq_left hu.1,min_eq_right hu.1]
  · intro a b c d hab hcd
    unfold copula
    simp only [min_def]
    split <;> split <;> split <;> split <;> linarith
  · norm_num [hq,joint,copula]

end

end CopulaInversion

#print axioms CopulaInversion.cdf_monotone
#print axioms CopulaInversion.discrete_marginal_breaks_copula_inversion
