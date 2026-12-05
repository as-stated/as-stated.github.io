import Mathlib.Analysis.SpecialFunctions.Pow.Real
import Mathlib.Analysis.Calculus.Deriv.Pow
import Mathlib.Analysis.Calculus.Deriv.Mul
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

/-!
TA-2026-027, claim c1. Scalar specialization of Equations (2)–(5) and Algorithm 1.
The infinite accepted execution stays at (4,4): the approximate direction is
zero although the true gradient is nonzero. Theorem 1's separate global-Lipschitz
premise is outside this certificate.
-/
namespace AsStatedLean.SecondWave.W62
noncomputable section

abbrev State := ℝ × ℝ

def M : ℝ := 2
def ε : ℝ := 1 / 4
def state0 : State := (4, 4)
def α₀ : ℝ := 1 / 2
def alphaSchedule (_k : ℕ) : ℝ := 1 / 2

def prevAlpha (k : ℕ) : ℝ := if k = 0 then α₀ else alphaSchedule (k - 1)
def chosenAlpha (k : ℕ) : ℝ := alphaSchedule k

def objective (z : State) : ℝ := (1 / 2 : ℝ) * (z.1 * z.2 - M) ^ 2

def trueGradient (z : State) : State :=
  ((z.1 * z.2 - M) * z.2, (z.1 * z.2 - M) * z.1)

def rapidGradient (z : State) : State :=
  (z.1 * (z.2 ^ 2) ^ (1 / 4 : ℝ) - M * z.2,
   z.2 * (z.1 ^ 2) ^ (1 / 4 : ℝ) - M * z.1)

def gradNormSquared (z : State) : ℝ :=
  (trueGradient z).1 ^ 2 + (trueGradient z).2 ^ 2

def gradNorm (z : State) : ℝ := Real.sqrt (gradNormSquared z)

def inStepRange (α : ℝ) : Prop := (-1 ≤ α ∧ α < 0) ∨ (0 < α ∧ α ≤ 1)

/-- Algorithm 1's exact two branches and weak line-search condition. The stop
case in Step 1 is represented by the absence of a transition when the gradient
norm is at most epsilon. -/
def algorithm1Step (ε prev α : ℝ) (z z' : State) : Prop :=
  inStepRange α ∧ objective z' ≤ objective z ∧
    ((|prev| ≤ ε ∧ ε < gradNorm z ∧
        z' = (z.1 + α * (-(trueGradient z).1), z.2 + α * (-(trueGradient z).2))) ∨
     (ε < |prev| ∧
        z' = (z.1 + α * (rapidGradient z).1, z.2 + α * (rapidGradient z).2)))

def trajectory (_k : ℕ) : State := state0

lemma epsilon_positive : 0 < ε := by norm_num [ε]

lemma alpha_zero_bounds : ε < α₀ ∧ α₀ < 1 := by norm_num [ε, α₀]

lemma alpha_schedule_bounds (k : ℕ) : ε < alphaSchedule k ∧ alphaSchedule k < 1 := by
  norm_num [ε, alphaSchedule]

lemma alpha_bridge (k : ℕ) : prevAlpha (k + 1) = chosenAlpha k := by
  simp [prevAlpha, chosenAlpha, alphaSchedule]

lemma prev_alpha_large (k : ℕ) : ε < |prevAlpha k| := by
  simp [prevAlpha, α₀, alphaSchedule, ε]
  norm_num

lemma chosen_alpha_allowed (k : ℕ) : inStepRange (chosenAlpha k) := by
  simp [inStepRange, chosenAlpha, alphaSchedule]
  norm_num

lemma initial_factors_nonzero : state0.1 ≠ 0 ∧ state0.2 ≠ 0 := by
  norm_num [state0]

lemma fourth_root_sixteen : (16 : ℝ) ^ (1 / 4 : ℝ) = 2 := by
  have h := Real.pow_rpow_inv_natCast (x := (2 : ℝ)) (n := 4) (by norm_num) (by norm_num)
  have hpow : (2 : ℝ) ^ 4 = 16 := by norm_num
  have hinv : (4 : ℝ)⁻¹ = (1 / 4 : ℝ) := by norm_num
  rw [← hpow, ← hinv]
  exact h

lemma fast_gradient_at_initial : rapidGradient state0 = (0, 0) := by
  have hroot : (16 : ℝ) ^ (1 / 4 : ℝ) = 2 := fourth_root_sixteen
  norm_num [rapidGradient, state0, M, hroot]

lemma true_gradient_at_initial : trueGradient state0 = (56, 56) := by
  norm_num [trueGradient, state0, M]

lemma true_gradient_norm_squared : gradNormSquared state0 = 6272 := by
  norm_num [gradNormSquared, trueGradient, state0, M]

lemma true_gradient_norm_above_epsilon : ε < gradNorm state0 := by
  apply lt_of_not_ge
  intro hle
  have hsq := (Real.sqrt_le_iff.mp hle).2
  rw [true_gradient_norm_squared, ε] at hsq
  norm_num at hsq

lemma objective_at_initial : objective state0 = 98 := by
  norm_num [objective, state0, M]

lemma objective_at_global_solution : objective (1, 2) = 0 := by
  norm_num [objective, M]

lemma initial_not_optimal : objective state0 > objective (1, 2) := by
  rw [objective_at_initial, objective_at_global_solution]
  norm_num

lemma objective_partial_u (z : State) :
    HasDerivAt (fun x : ℝ => objective (x, z.2)) ((z.1 * z.2 - M) * z.2) z.1 := by
  have hmul : HasDerivAt (fun x : ℝ => x * z.2) z.2 z.1 := by
    simpa using (hasDerivAt_id z.1).mul_const z.2
  have hlin : HasDerivAt (fun x : ℝ => x * z.2 - M) z.2 z.1 := hmul.sub_const M
  have hpow := hlin.pow 2
  have hscaled := hpow.const_mul (1 / 2 : ℝ)
  convert hscaled using 1 <;> simp [objective, M]
  ring

lemma objective_partial_v (z : State) :
    HasDerivAt (fun y : ℝ => objective (z.1, y)) ((z.1 * z.2 - M) * z.1) z.2 := by
  have hmul : HasDerivAt (fun y : ℝ => y * z.1) z.1 z.2 :=
    by simpa using (hasDerivAt_id z.2).mul_const z.1
  have hmul' : HasDerivAt (fun y : ℝ => z.1 * y) z.1 z.2 := by
    simpa only [mul_comm] using hmul
  have hlin : HasDerivAt (fun y : ℝ => z.1 * y - M) z.1 z.2 := by
    exact hmul'.sub_const M
  have hpow := hlin.pow 2
  have hscaled := hpow.const_mul (1 / 2 : ℝ)
  convert hscaled using 1 <;> simp [objective, M, mul_comm]
  ring

theorem true_gradient_is_objective_partial_derivative (z : State) :
    (deriv (fun x : ℝ => objective (x, z.2)) z.1 = (trueGradient z).1) ∧
    (deriv (fun y : ℝ => objective (z.1, y)) z.2 = (trueGradient z).2) := by
  constructor
  · simpa [trueGradient] using (objective_partial_u z).deriv
  · simpa [trueGradient] using (objective_partial_v z).deriv

def algorithm1InitialStateOK : Prop :=
  ε > 0 ∧ α₀ ∈ Set.Ioo ε 1 ∧ state0.1 ≠ 0 ∧ state0.2 ≠ 0

theorem source_initial_conditions : algorithm1InitialStateOK := by
  unfold algorithm1InitialStateOK
  rcases alpha_zero_bounds with ⟨hlo, hhi⟩
  rcases initial_factors_nonzero with ⟨hu, hv⟩
  constructor
  · exact epsilon_positive
  constructor
  · exact ⟨hlo, hhi⟩
  exact ⟨hu, hv⟩

theorem step_size_skips_true_gradient (k : ℕ) : ε < |prevAlpha k| := prev_alpha_large k

theorem selected_alpha_is_admissible (k : ℕ) : inStepRange (chosenAlpha k) := chosen_alpha_allowed k

theorem every_iteration_is_an_admissible_algorithm1_step :
    ∀ k : ℕ,
      algorithm1Step ε (prevAlpha k) (chosenAlpha k) (trajectory k) (trajectory (k + 1)) := by
  intro k
  have hg : rapidGradient (trajectory k) = (0, 0) := by
    simpa [trajectory] using fast_gradient_at_initial
  have hf : objective (trajectory (k + 1)) ≤ objective (trajectory k) := le_rfl
  refine ⟨chosen_alpha_allowed k, hf, Or.inr ⟨prev_alpha_large k, ?_⟩⟩
  simpa [trajectory, state0, chosenAlpha, alphaSchedule, fast_gradient_at_initial] using
    (show state0 =
      (state0.1 + chosenAlpha k * (rapidGradient state0).1,
       state0.2 + chosenAlpha k * (rapidGradient state0).2) by
      simp [chosenAlpha, alphaSchedule, fast_gradient_at_initial])

theorem trajectory_is_constant (k : ℕ) : trajectory (k + 1) = trajectory k := rfl

#print axioms true_gradient_is_objective_partial_derivative
#print axioms source_initial_conditions
#print axioms every_iteration_is_an_admissible_algorithm1_step
#print axioms initial_not_optimal

end
end W62
