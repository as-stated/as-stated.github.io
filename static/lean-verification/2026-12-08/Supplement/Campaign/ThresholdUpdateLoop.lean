import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace ThresholdUpdateLoop

noncomputable section
set_option maxHeartbeats 8000000

def gain (positive : Bool) : ℚ := if positive then 1 else 0
def filtered (pool : List Bool) (threshold : ℚ) := pool.filter (fun x => threshold ≤ gain x)
def step (threshold : ℚ) : ℚ := (9/10)*threshold
def iteratedThreshold (n : ℕ) : ℚ := (9/10)^n

theorem caller_can_reach_an_update_that_never_returns :
    filtered [true,false] 1 = [true] ∧
    ([true,false].filter (· != true)) = [false] ∧
    (∀ k : ℕ, 0 < k → (0 : ℚ) < (1/10) / (k : ℚ)) ∧
    (∀ n, 0 < iteratedThreshold n ∧ filtered [false] (iteratedThreshold n) = [] ∧
      filtered [] (iteratedThreshold n) = [] ∧
      iteratedThreshold (n+1) = step (iteratedThreshold n)) := by
  refine ⟨by norm_num [filtered,gain,List.filter_cons],by decide,?_,?_⟩
  · intro k hk
    positivity
  · intro n
    have hp : 0 < iteratedThreshold n := by unfold iteratedThreshold; positivity
    refine ⟨hp,?_,rfl,?_⟩
    · simp [filtered,gain,not_le.mpr hp]
    · simp [iteratedThreshold,step,pow_succ,mul_comm]

def removeFromBoth (pools : List Bool × List Bool) (x : Bool) :=
  (pools.1.filter (· != x),pools.2.filter (· != x))
def updateGuard (pool : List Bool) (n : ℕ) : Prop :=
  0 < iteratedThreshold n ∧ filtered pool (iteratedThreshold n) = []
def firstSelected : Option Bool := (filtered [true,false] 1).head?
def afterFirst : List Bool × List Bool :=
  match firstSelected with
  | none => ([true,false],[true,false])
  | some x => removeFromBoth ([true,false],[true,false]) x

theorem cutoff_is_unreachable_in_second_pool :
    firstSelected = some true ∧ afterFirst = ([false],[false]) ∧
    ∀ n, updateGuard afterFirst.2 n := by
  obtain ⟨h,_,_,hf⟩ := caller_can_reach_an_update_that_never_returns
  have hfirst : firstSelected = some true := by simp [firstSelected,h]
  have hafter : afterFirst = ([false],[false]) := by simp [afterFirst,hfirst,removeFromBoth]
  exact ⟨hfirst,hafter,fun n => by rw [hafter]; exact ⟨(hf n).1,(hf n).2.1⟩⟩

end

end ThresholdUpdateLoop

#print axioms ThresholdUpdateLoop.caller_can_reach_an_update_that_never_returns

#print axioms ThresholdUpdateLoop.cutoff_is_unreachable_in_second_pool
