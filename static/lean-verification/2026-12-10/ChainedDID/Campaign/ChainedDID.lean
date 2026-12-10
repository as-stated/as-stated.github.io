import Mathlib.Algebra.Order.Field.Rat
import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.FieldSimp
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.Ring

/-! Finite population for the rotating-panel expression in Proof 7, p. 25.
The targeted links use the cohort first treated in period two.
-/

namespace ChainedDID

inductive Cohort where
  | second | third | never
  deriving DecidableEq

inductive Link where
  | first | second
  deriving DecidableEq

inductive Period where
  | one | two | three
  deriving DecidableEq

structure Shocks where
  first : Bool
  second : Bool
  third : Bool

def previous : Link → Period
  | .first => .one
  | .second => .two

def current : Link → Period
  | .first => .two
  | .second => .three

def periodIndex : Period → ℕ
  | .one => 1
  | .two => 2
  | .three => 3

def start : Cohort → ℕ
  | .second => 2
  | .third => 3
  | .never => 4

def treated (c : Cohort) (t : Period) : Prop := start c ≤ periodIndex t

def observes (early : Bool) : Period → Bool
  | .one => early
  | .two => true
  | .three => !early

def pairObserved (early : Bool) (l : Link) : Bool :=
  observes early (previous l) && observes early (current l)

def indicator (b : Bool) : ℚ := if b then 1 else 0

def G (c : Cohort) : ℚ := indicator (decide (c = .second))

def thirdCohort (c : Cohort) : ℚ := indicator (decide (c = .third))

def C (c : Cohort) : ℚ := indicator (decide (c = .never))

def S (l : Link) (early : Bool) : ℚ := indicator (pairObserved early l)

def earlyProbability : Cohort → ℚ
  | .never => 1 / 4
  | _ => 1 / 2

def patternProbability (c : Cohort) (early : Bool) : ℚ :=
  if early then earlyProbability c else 1 - earlyProbability c

def designMass (c : Cohort) (early x : Bool) : ℚ :=
  (1 / 3) * patternProbability c early * (if x then 1 / 2 else 1 / 2)

def twoSum (f : Bool → ℚ) : ℚ := f false + f true

def cohortSum (f : Cohort → ℚ) : ℚ := f .second + f .third + f .never

def designExpect (f : Cohort → Bool → Bool → ℚ) : ℚ :=
  cohortSum (fun c => twoSum (fun r => twoSum (fun x => designMass c r x * f c r x)))

def noiseExpect (f : Shocks → ℚ) : ℚ :=
  twoSum (fun a => twoSum (fun b => twoSum (fun d => f ⟨a, b, d⟩))) / 8

def expect (f : Cohort → Bool → Bool → Shocks → ℚ) : ℚ :=
  designExpect (fun c r x => noiseExpect (f c r x))

def jointMass (c : Cohort) (early x : Bool) (_ : Shocks) : ℚ :=
  designMass c early x / 8

def sign (b : Bool) : ℚ := if b then 1 else -1

def shock (u : Shocks) : Period → Bool
  | .one => u.first
  | .two => u.second
  | .three => u.third

/-- Potential outcome for either treatment state. -/
def Y (t : Period) (_ : Bool) (u : Shocks) : ℚ :=
  (periodIndex t : ℚ) - 1 + sign (shock u t)

def trend (l : Link) (u : Shocks) : ℚ := Y (current l) false u - Y (previous l) false u

def rotationMass (early : Bool) : ℚ :=
  designExpect (fun _ r _ => indicator (r == early))

/-- Condition on the pattern, then combine using the original pattern shares. -/
def withinPattern (early : Bool) (f : Cohort → Bool → Bool → Shocks → ℚ) : ℚ :=
  expect (fun c r x u => indicator (r == early) * f c r x u) / rotationMass early

def mixtureExpect (f : Cohort → Bool → Bool → Shocks → ℚ) : ℚ :=
  rotationMass false * withinPattern false f + rotationMass true * withinPattern true f

def xCell (x z : Bool) : ℚ := indicator (x == z)

def conditionalPair (group : Cohort → ℚ) (l : Link) (z : Bool) : ℚ :=
  designExpect (fun c r x => group c * S l r * xCell x z) /
    designExpect (fun c _ x => group c * xCell x z)

def qG (l : Link) (x : Bool) : ℚ := conditionalPair G l x

def qC (l : Link) (x : Bool) : ℚ := conditionalPair C l x

def propensityFor (group : Cohort → ℚ) (z : Bool) : ℚ :=
  designExpect (fun c _ x => group c * xCell x z) /
    designExpect (fun c _ x => (group c + C c) * xCell x z)

def propensity (z : Bool) : ℚ := propensityFor G z

def odds (x : Bool) : ℚ := propensity x / (1 - propensity x)

def observedTreated (l : Link) : ℚ := designExpect (fun c r _ => G c * S l r)

def treatmentMass : ℚ := designExpect (fun c _ _ => G c)

def treatedWeight (l : Link) (c : Cohort) (r x : Bool) : ℚ :=
  (observedTreated l / (qG l x * treatmentMass)) *
    (G c * S l r / mixtureExpect (fun c r _ _ => G c * S l r))

def printedControlWeight (l : Link) (c : Cohort) (r x : Bool) : ℚ :=
  (observedTreated l / (qC l x * treatmentMass)) *
    (odds x * C c * S l r / mixtureExpect (fun c r x _ => odds x * C c * S l r))

def identifiedControlWeight (l : Link) (c : Cohort) (r x : Bool) : ℚ :=
  odds x * C c * S l r / (qC l x * treatmentMass)

def weightedTrend (w : Cohort → Bool → Bool → ℚ) (l : Link) : ℚ :=
  mixtureExpect (fun c r x u => w c r x * trend l u)

def inCell (c₀ : Cohort) (r₀ x₀ : Bool) (c : Cohort) (r x : Bool) : ℚ :=
  indicator (decide (c = c₀) && (r == r₀) && (x == x₀))

def cellMeanTrend (c₀ : Cohort) (r₀ x₀ : Bool) (l : Link) : ℚ :=
  expect (fun c r x u => inCell c₀ r₀ x₀ c r x * trend l u) /
    expect (fun c r x _ => inCell c₀ r₀ x₀ c r x)

def printedLink (l : Link) : ℚ :=
  weightedTrend (treatedWeight l) l - weightedTrend (printedControlWeight l) l

def identifiedLink (l : Link) : ℚ :=
  weightedTrend (treatedWeight l) l - weightedTrend (identifiedControlWeight l) l

def ATT (t : Period) : ℚ :=
  expect (fun c _ _ u => G c * (Y t true u - Y t false u)) / treatmentMass

theorem joint_law :
    (∀ c r x u, 0 < jointMass c r x u) ∧ expect (fun _ _ _ _ => 1) = 1 := by
  constructor
  · intro c r x u
    cases c <;> cases r <;> cases x <;>
      norm_num [jointMass, designMass, patternProbability, earlyProbability]
  · norm_num [expect, noiseExpect, designExpect, cohortSum, twoSum, designMass,
      patternProbability, earlyProbability]

theorem treatment_and_rotation :
    (∀ c t v, periodIndex t ≤ periodIndex v → treated c t → treated c v) ∧
    (∀ c t u, Y t (decide (periodIndex t ≥ start c)) u = Y t false u) ∧
    (∀ r, pairObserved r .first = r ∧ pairObserved r .second = !r) ∧
    rotationMass true = 5 / 12 ∧ rotationMass false = 7 / 12 := by
  refine ⟨fun c t v h h' => le_trans h' h, fun _ _ _ => rfl, ?_, ?_, ?_⟩
  · intro r
    cases r <;> decide
  · norm_num [rotationMass, designExpect, cohortSum, twoSum, designMass,
      patternProbability, earlyProbability, indicator]
  · norm_num [rotationMass, designExpect, cohortSum, twoSum, designMass,
      patternProbability, earlyProbability, indicator]

theorem mixture_is_population (f : Cohort → Bool → Bool → Shocks → ℚ) :
    mixtureExpect f = expect f := by
  obtain ⟨_, _, _, htrue, hfalse⟩ := treatment_and_rotation
  simp [mixtureExpect, withinPattern, htrue, hfalse, expect, noiseExpect,
    designExpect, cohortSum, twoSum, indicator]
  ring

/-- The conditional trend after fixing any cohort, pattern and covariate cell
is one. The three signs each have their independent fair distribution in every cell. -/
theorem cell_trends (c : Cohort) (r x : Bool) (u : Shocks) (l : Link) :
    jointMass c r x u = designMass c r x / 8 ∧ noiseExpect (trend l) = 1 := by
  refine ⟨rfl, ?_⟩
  cases l <;>
    norm_num [noiseExpect, trend, twoSum, Y, sign, shock, previous, current, periodIndex]

theorem observed_probabilities (x : Bool) :
    propensity x = 1 / 2 ∧ qG .first x = 1 / 2 ∧ qG .second x = 1 / 2 ∧
    qC .first x = 1 / 4 ∧ qC .second x = 3 / 4 ∧ odds x = 1 := by
  cases x <;>
    norm_num [odds, propensity, propensityFor, qG, qC, conditionalPair, designExpect, cohortSum,
      twoSum, G, C, S, xCell, designMass, patternProbability, earlyProbability,
      indicator, pairObserved, observes, current, previous]

theorem third_cohort_probabilities (x : Bool) :
    propensityFor thirdCohort x = 1 / 2 ∧
    conditionalPair thirdCohort .first x = 1 / 2 ∧
    conditionalPair thirdCohort .second x = 1 / 2 := by
  cases x <;>
    norm_num [propensityFor, conditionalPair, designExpect, cohortSum, twoSum,
      thirdCohort, C, S, xCell, designMass, patternProbability, earlyProbability,
      indicator, pairObserved, observes, current, previous]

theorem interior_logit_fit (q : ℝ) (h0 : 0 < q) (h1 : q < 1) :
    ∃ a b : ℝ, b = 0 ∧ ∀ x : Bool,
      (1 + Real.exp (-(a + b * (if x then 1 else 0))))⁻¹ = q := by
  have hd : 0 < 1 - q := sub_pos.mpr h1
  refine ⟨Real.log (q / (1 - q)), 0, rfl, ?_⟩
  intro x
  rw [zero_mul, add_zero, Real.exp_neg, Real.exp_log (div_pos h0 hd)]
  field_simp [ne_of_gt h0, ne_of_gt hd]
  ring

theorem information_positive (q a b : ℝ) (h0 : 0 < q) (h1 : q < 1)
    (hne : a ≠ 0 ∨ b ≠ 0) : 0 < (q * (1 - q) / 2) * (a ^ 2 + (a + b) ^ 2) := by
  have hf : 0 < q * (1 - q) / 2 := div_pos (mul_pos h0 (sub_pos.mpr h1)) (by norm_num)
  apply mul_pos hf
  rcases hne with ha | hb
  · exact add_pos_of_pos_of_nonneg (sq_pos_of_ne_zero ha) (sq_nonneg _)
  · by_cases ha : a = 0
    · simpa [ha] using sq_pos_of_ne_zero hb
    · exact add_pos_of_pos_of_nonneg (sq_pos_of_ne_zero ha) (sq_nonneg _)

theorem weighted_trend (w : Cohort → Bool → Bool → ℚ) (l : Link) :
    weightedTrend w l = designExpect w := by
  rw [weightedTrend, mixture_is_population, expect]
  congr 1
  funext c r x
  cases l <;>
    norm_num [noiseExpect, trend, twoSum, Y, sign, shock, previous, current, periodIndex] <;>
    ring

theorem conditional_cell_mean (c₀ : Cohort) (r₀ x₀ : Bool) (l : Link) :
    cellMeanTrend c₀ r₀ x₀ l = 1 := by
  have hn := weighted_trend (inCell c₀ r₀ x₀) l
  simp only [weightedTrend, mixture_is_population] at hn
  have hd : expect (fun c r x _ => inCell c₀ r₀ x₀ c r x) =
      designExpect (inCell c₀ r₀ x₀) := by
    unfold expect
    congr 1
    funext c r x
    unfold noiseExpect twoSum
    ring
  rw [cellMeanTrend, hn, hd]
  cases c₀ <;> cases r₀ <;> cases x₀ <;>
    norm_num [inCell, designExpect, cohortSum, twoSum, designMass, patternProbability,
      earlyProbability, indicator]

theorem normalization (l : Link) :
    treatmentMass = 1 / 3 ∧
    observedTreated l = 1 / 6 ∧
    mixtureExpect (fun c r x _ => odds x * C c * S l r) =
      (match l with | .first => 1 / 12 | .second => 1 / 4) := by
  rw [mixture_is_population]
  have h : ∀ x, odds x = 1 := fun x => (observed_probabilities x).2.2.2.2.2
  cases l <;>
    norm_num [h, treatmentMass, observedTreated, expect, noiseExpect, designExpect,
      cohortSum, twoSum, S, G, C, designMass, patternProbability, earlyProbability,
      indicator, pairObserved, observes, current, previous]

theorem identification_cancellation (l : Link) (c : Cohort) (r x : Bool) :
    (observedTreated l / (qC l x * treatmentMass)) *
      (odds x * C c * S l r / observedTreated l) =
      identifiedControlWeight l c r x := by
  have hf : ∀ x, qC .first x = 1 / 4 := fun x => (observed_probabilities x).2.2.2.1
  have hs : ∀ x, qC .second x = 3 / 4 := fun x => (observed_probabilities x).2.2.2.2.1
  have h := normalization l
  cases l <;>
    norm_num [identifiedControlWeight, hf, hs, h.1, h.2.1] <;> ring

theorem treated_trend (l : Link) : weightedTrend (treatedWeight l) l = 1 := by
  rw [weighted_trend]
  have hq : ∀ x, qG l x = 1 / 2 := by
    intro x
    cases l
    · exact (observed_probabilities x).2.1
    · exact (observed_probabilities x).2.2.1
  have hm :
      mixtureExpect (fun c r _ _ => G c * S l r) = observedTreated l := by
    cases l <;>
      norm_num [mixture_is_population, observedTreated, expect, noiseExpect,
        designExpect, cohortSum, twoSum, S, G, designMass, patternProbability,
        earlyProbability, indicator, pairObserved, observes, current, previous]
  have h := normalization l
  unfold treatedWeight
  rw [hm]
  cases l <;>
    norm_num [hq, h.1, h.2.1, designExpect, cohortSum, twoSum,
      S, G, designMass, patternProbability, earlyProbability, indicator, pairObserved,
      observes, current, previous]

theorem control_trends (l : Link) :
    weightedTrend (printedControlWeight l) l =
      (match l with | .first => 2 | .second => 2 / 3) ∧
    weightedTrend (identifiedControlWeight l) l = 1 := by
  rw [weighted_trend, weighted_trend]
  have hf : ∀ x, qC .first x = 1 / 4 := fun x => (observed_probabilities x).2.2.2.1
  have hs : ∀ x, qC .second x = 3 / 4 := fun x => (observed_probabilities x).2.2.2.2.1
  have ho : ∀ x, odds x = 1 := fun x => (observed_probabilities x).2.2.2.2.2
  have h := normalization l
  unfold printedControlWeight identifiedControlWeight
  rw [h.2.2]
  cases l <;>
    norm_num [h.1, h.2.1,
      hf, hs, ho, designExpect, cohortSum, twoSum, C, S, designMass,
      patternProbability, earlyProbability, indicator, pairObserved, observes,
      current, previous]

theorem att_zero (t : Period) : ATT t = 0 := by
  simp [ATT, Y, expect, designExpect, noiseExpect, cohortSum, twoSum]

theorem appendix_counterexample :
    printedLink .first = -1 ∧ printedLink .second = 1 / 3 ∧
    printedLink .first + printedLink .second = -(2 / 3) ∧
    (∀ t, ATT t = 0) ∧
    identifiedLink .first = 0 ∧ identifiedLink .second = 0 := by
  have p1 : printedLink .first = -1 := by
    norm_num [printedLink, treated_trend, (control_trends .first).1]
  have p2 : printedLink .second = 1 / 3 := by
    norm_num [printedLink, treated_trend, (control_trends .second).1]
  refine ⟨p1, p2, ?_, att_zero, ?_, ?_⟩
  · norm_num [p1, p2]
  · simp [identifiedLink, treated_trend, (control_trends .first).2]
  · simp [identifiedLink, treated_trend, (control_trends .second).2]

end ChainedDID

#print axioms ChainedDID.joint_law
#print axioms ChainedDID.treatment_and_rotation
#print axioms ChainedDID.mixture_is_population
#print axioms ChainedDID.cell_trends
#print axioms ChainedDID.observed_probabilities
#print axioms ChainedDID.third_cohort_probabilities
#print axioms ChainedDID.interior_logit_fit
#print axioms ChainedDID.information_positive
#print axioms ChainedDID.weighted_trend
#print axioms ChainedDID.conditional_cell_mean
#print axioms ChainedDID.normalization
#print axioms ChainedDID.identification_cancellation
#print axioms ChainedDID.treated_trend
#print axioms ChainedDID.control_trends
#print axioms ChainedDID.att_zero
#print axioms ChainedDID.appendix_counterexample
