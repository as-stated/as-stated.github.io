import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace SatisficingPaths

noncomputable section

def payoff₁ (p q : ℝ) := (2*p-1)*(2*q-1)
def payoff₂ (p q : ℝ) := -payoff₁ p q
def mixed (p : ℝ) : Prop := p ∈ Set.Icc (0 : ℝ) 1
def satisfied₁ (p q : ℝ) := ∀ p', mixed p' → payoff₁ p' q ≤ payoff₁ p q
def satisfied₂ (p q : ℝ) := ∀ q', mixed q' → payoff₂ p q' ≤ payoff₂ p q
def equilibrium (p q : ℝ) := mixed p ∧ mixed q ∧ satisfied₁ p q ∧ satisfied₂ p q
def legal (p q p' q' : ℝ) :=
  mixed p' ∧ mixed q' ∧ (satisfied₁ p q → p' = p) ∧ (satisfied₂ p q → q' = q)

theorem two_player_game_needs_three_profiles :
    mixed 1 ∧ ¬ equilibrium 1 1 ∧
    (∀ p q, legal 1 1 p q → ¬ equilibrium p q) ∧
    legal 1 1 1 (1/4) ∧ legal 1 (1/4) (1/2) (1/2) ∧ equilibrium (1/2) (1/2) := by
  have h0 : mixed 0 := by norm_num [mixed, Set.mem_Icc]
  have h1 : mixed 1 := by norm_num [mixed, Set.mem_Icc]
  have hq : mixed (1/4) := by norm_num [mixed, Set.mem_Icc]
  have hh : mixed (1/2) := by norm_num [mixed, Set.mem_Icc]
  have start₁ : satisfied₁ 1 1 := by
    intro p hp
    have hp' := hp.2
    norm_num [payoff₁]
    linarith
  have noPure : ∀ q, ¬equilibrium 1 q := by
    intro q h
    have hq0 := h.2.2.2 0 h0
    have hp0 := h.2.2.1 0 h0
    norm_num [payoff₁, payoff₂] at hq0 hp0
    linarith
  refine ⟨h1, noPure 1, ?_, ⟨h1,hq,fun _ => rfl,?_⟩,
    ⟨hh,hh,?_,?_⟩, ⟨hh,hh,?_,?_⟩⟩
  · intro p q hl hn
    rw [hl.2.2.1 start₁] at hn
    exact noPure q hn
  · intro hs
    have h := hs 0 h0
    norm_num [payoff₁, payoff₂] at h
  · intro hs
    have h := hs 0 h0
    norm_num [payoff₁] at h
  · intro hs
    have h := hs 0 h0
    norm_num [payoff₁, payoff₂] at h
  · intro p _
    norm_num [payoff₁]
  · intro q _
    norm_num [payoff₁, payoff₂]

end

end SatisficingPaths

#print axioms SatisficingPaths.two_player_game_needs_three_profiles

