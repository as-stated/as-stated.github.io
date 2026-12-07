import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace ZeroEstimate

noncomputable section

def plant (u : ℝ) : ℝ := u
def estimateUpdate (estimate deltaInput deltaOutput : ℝ) : ℝ :=
  estimate + deltaInput*(deltaOutput-estimate*deltaInput)/(1+deltaInput^2)
def reset (epsilon estimate : ℝ) : ℝ := if |estimate| ≤ epsilon then 0 else estimate
def control (lambda estimate input gap : ℝ) : ℝ :=
  input + (1/2)*estimate*gap/(lambda+estimate^2)
def seed (i : Bool) : ℝ := if i then 1 else 0
def input : ℕ → Bool → ℝ := fun _ => seed
def output : ℕ → Bool → ℝ := fun _ => seed
def initialInput (i : Bool) : ℝ := seed i
def estimate : ℕ → Bool → ℝ := fun _ _ => 0

theorem zero_reset_seed_permits_persistent_disagreement
    (epsilon gain : ℝ) (he : 0 < epsilon) (_hgain : 0 < gain)
    (gap : ℕ → Bool → ℝ) :
    (∀ u v : ℝ, plant u - plant v = 1 * (u-v)) ∧
    (∀ i, initialInput i = input 0 i ∧ estimate 0 i = 0) ∧
    (∀ n i, output (n+1) i = plant (input n i)) ∧
    (∀ n i, estimate (n+1) i = reset epsilon
      (estimateUpdate (estimate n i) (input (n+1) i-input n i)
        (output (n+1) i-output n i))) ∧
    (∀ n i, input (n+1) i = control gain (estimate n i) (input n i) (gap n i)) ∧
    (∀ n, |output n true-output n false| = 1) := by
  refine ⟨by simp [plant],by simp [initialInput,input,estimate],by simp [output,plant,input],
    ?_,by simp [input,control,estimate],by norm_num [output,seed]⟩
  intro n i
  simp [reset,estimateUpdate,input,output,estimate,le_of_lt he]

end

end ZeroEstimate

#print axioms ZeroEstimate.zero_reset_seed_permits_persistent_disagreement
