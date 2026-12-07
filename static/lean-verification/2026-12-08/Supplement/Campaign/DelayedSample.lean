import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace DelayedSample

noncomputable section

def loss (round : ℕ) (x : ℝ) := if round = 1 then -x else 0
def delay (round : ℕ) : ℕ := if round = 1 then 2 else 1
def slope (round : ℕ) : ℝ := if round = 1 then -1 else 0
def ready (round query : ℕ) : Prop := round+delay round-1 < query
def zeta := (1 : ℝ)/Real.sqrt 5
def minimizer (coefficient : ℝ) : ℝ := if 0 < coefficient then -1 else 1

lemma chooses_linear_minimum (a : ℝ) :
    minimizer a ∈ Set.Icc (-1 : ℝ) 1 ∧
    ∀ x ∈ Set.Icc (-1 : ℝ) 1, a*minimizer a ≤ a*x := by
  unfold minimizer
  by_cases h : 0 < a
  · rw [ite_eq_left h]
    refine ⟨by norm_num,fun x hx => ?_⟩
    gcongr
    exact hx.1
  · rw [ite_eq_right h]
    refine ⟨by norm_num, fun x hx => ?_⟩
    exact mul_le_mul_of_nonpos_left hx.2 (le_of_not_gt h)

theorem one_missing_gradient_violates_sampled_action_bound :
    (∀ r : ℕ, |slope r| ≤ 1) ∧
    delay 1 + delay 2 + delay 3 + delay 4 = 5 ∧
    ¬ ready 1 2 ∧
    (0 : ℝ) < zeta ∧ zeta < 1 ∧
    ∀ noise : ℝ, 0 < noise → noise < zeta →
      minimizer noise = -1 ∧ minimizer (noise+zeta*slope 1)=1 ∧
      |minimizer noise - minimizer (noise+zeta*slope 1)| > zeta*2*1*1 := by
  have hz : 0 < zeta := by unfold zeta; positivity
  have hs : 1 < Real.sqrt 5 := (Real.lt_sqrt (by norm_num)).2 (by norm_num)
  have hzl : zeta < 1 := by
    unfold zeta
    apply (div_lt_iff₀ (by positivity)).2
    linarith
  refine ⟨?_,by decide,by norm_num [ready,delay],hz,hzl,?_⟩
  · intro r
    by_cases h : r=1 <;> norm_num [slope,h]
  · intro noise hn hlt
    have hc : ¬ 0 < noise+zeta*slope 1 := by norm_num [slope]; linarith
    rw [show minimizer noise = -1 by simp [minimizer,hn],
      show minimizer (noise+zeta*slope 1) = 1 by simp [minimizer,hc]]
    norm_num
    linarith

end

end DelayedSample

#print axioms DelayedSample.chooses_linear_minimum
#print axioms DelayedSample.one_missing_gradient_violates_sampled_action_bound
