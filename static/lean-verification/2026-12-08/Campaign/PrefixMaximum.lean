import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace PrefixMaximum

noncomputable section

def loss (x : ℝ) := (Real.sqrt x - 1)^2
def gradient (x : ℝ) := (1 - 1 / Real.sqrt x) / 2
def run : ℕ → ℝ
  | 0 => 4
  | n+1 => run n - gradient (run n)

lemma positive_orbit : ∀ n, 1 < run n := by
  intro n
  induction n with
  | zero => norm_num [run]
  | succ n ih =>
    rw [run]
    set x := run n
    have hn : 0 < x := by linarith
    have hs : 1 < Real.sqrt x := (Real.lt_sqrt (by norm_num)).2 (by linarith)
    have hv : Real.sqrt x ^ 2 = x := Real.sq_sqrt (le_of_lt hn)
    have hprod : 0 < 2 * Real.sqrt x := by positivity
    have hbound : 1 - 1 / Real.sqrt x < 2 * (x-1) := by
      have hd := (div_lt_iff₀ (show 0 < Real.sqrt x by linarith)).2
        (show Real.sqrt x - 1 < 2*(x-1)*Real.sqrt x by
          nlinarith [mul_pos (show 0 < Real.sqrt x-1 by linarith)
            (show 0 < 2*Real.sqrt x^2 + 2*Real.sqrt x - 1 by nlinarith)])
      rw [sub_div,div_self (by positivity)] at hd
      exact hd
    unfold gradient
    linarith

theorem scalar_prefix_violates_loss_bound :
    (∀ x : ℝ, 0 ≤ loss x) ∧ loss 1 = 0 ∧
    (∀ n, 1 < run n) ∧ run 1 = 15/4 ∧
    ¬ (∀ t : ℕ, 1 ≤ t → t ≤ 25 →
      |gradient (run t)| ≤ Real.sqrt (loss (run 0) - loss 1) / Real.sqrt 25) := by
  have sq4 : Real.sqrt 4 = 2 := by
    rw [show (4 : ℝ) = 2^2 by norm_num, Real.sqrt_sq (by norm_num)]
  have sq25 : Real.sqrt 25 = 5 := by
    rw [show (25 : ℝ) = 5^2 by norm_num, Real.sqrt_sq (by norm_num)]
  have hrun : run 1 = 15/4 := by norm_num [run, gradient, sq4]
  refine ⟨fun x => sq_nonneg _, by simp [loss], positive_orbit, hrun, ?_⟩
  intro h
  have hb := h 1 (by norm_num) (by norm_num)
  rw [hrun] at hb
  norm_num [run, loss, sq4, sq25, gradient] at hb
  have hs : Real.sqrt (15 : ℝ) ^ 2 = 15 := Real.sq_sqrt (by norm_num)
  have hlarge : 10/3 < Real.sqrt (15 : ℝ) := by
    by_contra! hsmall
    nlinarith [Real.sqrt_nonneg (15 : ℝ)]
  have hrec : 2 / Real.sqrt (15 : ℝ) < 3/5 := by
    apply (div_lt_iff₀ (by positivity)).mpr
    linarith
  have hgrad : 1/5 < (1 - 2 / Real.sqrt (15 : ℝ)) / 2 := by linarith
  exact (not_lt_of_ge (le_trans (le_abs_self _) hb)) hgrad

end

end PrefixMaximum

#print axioms PrefixMaximum.positive_orbit
#print axioms PrefixMaximum.scalar_prefix_violates_loss_bound


