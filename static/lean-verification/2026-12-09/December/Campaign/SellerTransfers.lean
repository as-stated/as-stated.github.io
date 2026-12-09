import Mathlib.Basic.Real.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Ring
import Mathlib.Tactic.Positivity

namespace SellerTransfers
noncomputable section

def singleUtility (v x : ℝ) := v*x - x^2
def firstUtility (v x : ℝ) := v - 1 + x - x^2
def outcomes (bobFirst : Bool) : (ℝ × ℝ) × (ℝ × ℝ) :=
  let x : ℝ := 1/2
  let first := x^2
  let second := (1-x)*1^2
  ((x,(1-x)*1), if bobFirst then (second,first) else (first,second))

theorem last_choice_unique (v x : ℝ) (hv : 2 ≤ v) (hx : x < 1) :
    singleUtility v x < singleUtility v 1 := by
  have hp : 0 < (1-x)*(v-1-x) := mul_pos (by linarith) (by linarith)
  unfold singleUtility
  nlinarith

theorem first_choice_unique (v x : ℝ) (hx : x ≠ 1/2) :
    firstUtility v x < firstUtility v (1/2) := by
  have hp : 0 < (x-1/2)^2 := by positivity
  unfold firstUtility
  nlinarith

theorem same_allocations_different_payments :
    (outcomes false).1 = (1/2,1/2) ∧
    (outcomes true).1 = (1/2,1/2) ∧
    (outcomes false).2 = (1/4,1/2) ∧
    (outcomes true).2 = (1/2,1/4) ∧
    (outcomes false).2 ≠ (outcomes true).2 := by
  norm_num [outcomes, Prod.mk.injEq]

#print axioms SellerTransfers.last_choice_unique
#print axioms SellerTransfers.first_choice_unique
#print axioms SellerTransfers.same_allocations_different_payments
end
end SellerTransfers

