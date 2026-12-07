import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace DelayedRegretBlocks

noncomputable section

def epsilon : ℝ := 1/64
def instances : ℕ := 128^2
def boundRhs (r : ℝ) := 48*Real.sqrt r + 24*Real.sqrt (5*r) + 24*epsilon*r
def delayedBlockLoss (e : ℝ) := (-e)*(-1) + (-1)*(-1) + 1*1 + e*1
def fullBlockLoss (e : ℝ) := (-e)*(-1) + (-1)*1 + 1*1 + e*1
def play (a : ℝ) := if 0 < a then (-1:ℝ) else 1

theorem four_round_noise_interval_produces_pathwise_violation :
    (∀ n ζ : ℝ, 0 < ζ → 0 < n → n < epsilon*ζ →
      (play n, play n, play (n-ζ*(1+epsilon)), play (n-ζ*epsilon)) = (-1,-1,1,1) ∧
      (play n, play (n-ζ*epsilon), play (n-ζ*(1+epsilon)), play (n-ζ*epsilon)) = (-1,1,1,1)) ∧
    (∀ x : ℝ, (-epsilon)*x+(-1)*x+1*x+epsilon*x=0) ∧
    delayedBlockLoss epsilon = 2+2*epsilon ∧ fullBlockLoss epsilon = 2*epsilon ∧
    boundRhs instances < (instances : ℝ)*delayedBlockLoss epsilon := by
  refine ⟨?_,fun _ => by ring,by unfold delayedBlockLoss; ring,by unfold fullBlockLoss; ring,?_⟩
  · intro n ζ hz hn h
    have h₁ : ¬0<n-ζ*epsilon := by nlinarith
    have h₂ : ¬0<n-ζ*(1+epsilon) := by nlinarith
    simp [play,hn,h₁,h₂]
  · have h1 : Real.sqrt ((instances : ℝ)) = 128 := by
      rw [show (instances : ℝ) = (128:ℝ)^2 by norm_num [instances],Real.sqrt_sq (by norm_num)]
    have h2 : Real.sqrt (5*(instances:ℝ)) < 384 := by
      apply (Real.sqrt_lt (by positivity) (by positivity)).2
      norm_num [instances]
    unfold boundRhs
    rw [h1]
    norm_num [instances,delayedBlockLoss,epsilon] at h2 ⊢
    linarith

def blockSlopes : List ℝ := [-epsilon,-1,1,epsilon]
def blockDelays : List ℕ := [2,1,1,1]
def blockPrefix (delayed : Bool) (t : ℕ) : ℝ :=
  ((List.range t).filter (fun j => !delayed || decide (j+blockDelays[j]! ≤ t))).foldl
    (fun running j => running + blockSlopes[j]!) 0

theorem trace_and_positive_probabilities_for_repeated_blocks :
    blockSlopes.sum=0 ∧ blockDelays.sum=5 ∧
    (List.range 4).map (blockPrefix true)=[0,0,-1-epsilon,-epsilon] ∧
    (List.range 4).map (blockPrefix false)=[0,-epsilon,-1-epsilon,-epsilon] ∧
    (∀ ζ : ℝ, 0 < ζ → ζ ≤ 1 → 0 < epsilon*ζ ∧ epsilon*ζ < 1 ∧
      ∀ draws : ℕ, 0 < (epsilon*ζ)^draws) := by
  refine ⟨?_,by decide,?_,?_,?_⟩
  · norm_num [blockSlopes,epsilon]
  · norm_num [blockPrefix,blockSlopes,blockDelays,epsilon,List.range_succ,List.filter_append,
      List.foldl_append]
  · norm_num [blockPrefix,blockSlopes,blockDelays,epsilon,List.range_succ,List.filter_append,
      List.foldl_append]
  · intro ζ hz h
    have he : 0 < epsilon*ζ := by unfold epsilon; positivity
    exact ⟨he,by unfold epsilon; linarith,fun n => pow_pos he n⟩

theorem repeated_blocks_clear_feedback_and_scale_exact_losses :
    (List.range 4).all (fun j => j + blockDelays[j]! ≤ 4) = true ∧
    (∀ blocks : ℕ, (List.replicate blocks blockSlopes.sum).sum = 0) ∧
    (List.replicate instances (delayedBlockLoss epsilon)).sum =
      (instances:ℝ)*delayedBlockLoss epsilon ∧
    (List.replicate instances (fullBlockLoss epsilon)).sum =
      (instances:ℝ)*fullBlockLoss epsilon ∧
    Real.sqrt (4*(instances:ℝ))=256 ∧
    boundRhs instances < (List.replicate instances (delayedBlockLoss epsilon)).sum := by
  have hsum := trace_and_positive_probabilities_for_repeated_blocks.1
  have rep (x : ℝ) : (List.replicate instances x).sum = (instances:ℝ)*x := by
    simp [List.sum_replicate]
  refine ⟨by decide,fun k => by simp [hsum],rep _,rep _,?_,?_⟩
  · rw [show 4*(instances:ℝ) = 256^2 by norm_num [instances],Real.sqrt_sq (by norm_num)]
  · rw [rep]
    exact four_round_noise_interval_produces_pathwise_violation.2.2.2.2

end

end DelayedRegretBlocks

#print axioms DelayedRegretBlocks.four_round_noise_interval_produces_pathwise_violation

#print axioms DelayedRegretBlocks.trace_and_positive_probabilities_for_repeated_blocks

#print axioms DelayedRegretBlocks.repeated_blocks_clear_feedback_and_scale_exact_losses
