import Campaign.ChainedDID

namespace ChainedDID

structure FiniteUnit where
  cohort : Cohort
  early : Bool
  covariate : Bool
  shocks : Shocks

structure ObservedRow where
  cohort : Cohort
  covariate : Bool
  values : Period → Option ℚ

def recordOf (u : FiniteUnit) : ObservedRow where
  cohort := u.cohort
  covariate := u.covariate
  values t := if observes u.early t then
      some (Y t (decide (start u.cohort ≤ periodIndex t)) u.shocks)
    else none

def rowExpect (early : Bool) (test : FiniteUnit → ℚ) : ℚ :=
  withinPattern early (fun c r x u => test ⟨c, r, x, u⟩)

/-- Product experiment for a prescribed sample schedule of the two patterns. -/
def sampleExpect : List Bool → (List FiniteUnit → ℚ) → ℚ
  | [], test => test []
  | early :: rest, test =>
    rowExpect early (fun u => sampleExpect rest (fun units => test (u :: units)))

def sampleProduct : List (FiniteUnit → ℚ) → List FiniteUnit → ℚ
  | test :: tests, u :: units => test u * sampleProduct tests units
  | _, _ => 1

theorem expect_mul_const (test : Cohort → Bool → Bool → Shocks → ℚ) (a : ℚ) :
    expect (fun c r x u => test c r x u * a) = expect test * a := by
  have h : (fun c r x => noiseExpect (fun u => test c r x u * a)) =
      fun c r x => noiseExpect (test c r x) * a := by
    funext c r x
    unfold noiseExpect twoSum
    ring
  unfold expect
  rw [h]
  unfold designExpect cohortSum twoSum
  ring

theorem row_mul_const (early : Bool) (test : FiniteUnit → ℚ) (a : ℚ) :
    rowExpect early (fun u => test u * a) = rowExpect early test * a := by
  unfold rowExpect withinPattern
  have h : (fun c r x u => indicator (r == early) * (test ⟨c, r, x, u⟩ * a)) =
      fun c r x u => (indicator (r == early) * test ⟨c, r, x, u⟩) * a := by
    funext c r x u
    exact (mul_assoc _ _ _).symm
  rw [h, expect_mul_const]
  ring

theorem row_law (early : Bool) :
    rowExpect early (fun _ => 1) = 1 ∧
    rowExpect early (fun u => indicator (u.early == early)) = 1 := by
  cases early <;>
    norm_num [rowExpect, withinPattern, rotationMass, expect, designExpect, noiseExpect,
      cohortSum, twoSum, designMass, patternProbability, earlyProbability, indicator]

theorem twoSum_nonnegative (f : Bool → ℚ) (h : ∀ b, 0 ≤ f b) : 0 ≤ twoSum f :=
  add_nonneg (h false) (h true)

theorem row_nonnegative (early : Bool) (test : FiniteUnit → ℚ) (h : ∀ u, 0 ≤ test u) :
    0 ≤ rowExpect early test := by
  have hp : 0 ≤ rotationMass early := by
    obtain ⟨_, _, _, ht, hf⟩ := treatment_and_rotation
    cases early <;> norm_num [ht, hf]
  have hAtom (c : Cohort) (r x : Bool) :
      0 ≤ designMass c r x * noiseExpect
        (fun u => indicator (r == early) * test ⟨c, r, x, u⟩) := by
    apply mul_nonneg
    · cases c <;> cases r <;> cases x <;>
        norm_num [designMass, patternProbability, earlyProbability]
    · unfold noiseExpect
      refine div_nonneg
        (twoSum_nonnegative _ (fun a => twoSum_nonnegative _ (fun b =>
          twoSum_nonnegative _ (fun d => ?_)))) (by norm_num)
      apply mul_nonneg _ (h ⟨c, r, x, ⟨a, b, d⟩⟩)
      cases (r == early) <;> norm_num [indicator]
  have hCohort (c : Cohort) :
      0 ≤ twoSum (fun r => twoSum (fun x => designMass c r x * noiseExpect
        (fun u => indicator (r == early) * test ⟨c, r, x, u⟩))) :=
    twoSum_nonnegative _ (fun r => twoSum_nonnegative _ (hAtom c r))
  unfold rowExpect withinPattern expect designExpect cohortSum
  exact div_nonneg
    (add_nonneg (add_nonneg (hCohort .second) (hCohort .third)) (hCohort .never)) hp

theorem sample_normalized (patterns : List Bool) :
    sampleExpect patterns (fun _ => 1) = 1 := by
  induction patterns with
  | nil => rfl
  | cons early rest ih =>
    change rowExpect early (fun _ => sampleExpect rest (fun _ => 1)) = 1
    rw [ih]
    exact (row_law early).1

theorem sample_nonnegative (patterns : List Bool) (test : List FiniteUnit → ℚ)
    (h : ∀ units, 0 ≤ test units) : 0 ≤ sampleExpect patterns test := by
  induction patterns generalizing test with
  | nil => exact h []
  | cons early rest ih =>
    exact row_nonnegative early _ (fun u => ih _ (fun units => h (u :: units)))

theorem sample_mul_const (patterns : List Bool) (test : List FiniteUnit → ℚ) (a : ℚ) :
    sampleExpect patterns (fun units => test units * a) = sampleExpect patterns test * a := by
  induction patterns generalizing test with
  | nil => rfl
  | cons early rest ih =>
    have h : (fun u => sampleExpect rest (fun units => test (u :: units) * a)) =
        fun u => sampleExpect rest (fun units => test (u :: units)) * a := by
      funext u
      exact ih (fun units => test (u :: units))
    simp only [sampleExpect, h, row_mul_const]

/-- Taking indicator functions as tests gives the finite-event factorization
for independent draws within and across both rotation patterns. -/
theorem independent_draws (schedule : List (Bool × (FiniteUnit → ℚ))) :
    sampleExpect (schedule.map Prod.fst) (sampleProduct (schedule.map Prod.snd)) =
      (schedule.map fun item => rowExpect item.1 item.2).prod := by
  induction schedule with
  | nil => rfl
  | cons first rest ih =>
    let restProduct := sampleProduct (rest.map Prod.snd)
    let restPatterns := rest.map Prod.fst
    let restMean := (rest.map fun item => rowExpect item.1 item.2).prod
    change rowExpect first.1
      (fun u => sampleExpect restPatterns (fun units => first.2 u * restProduct units)) =
      rowExpect first.1 first.2 * restMean
    have h : (fun u =>
        sampleExpect restPatterns (fun units => first.2 u * restProduct units)) =
        fun u => first.2 u * restMean := by
      funext u
      rw [show (fun units => first.2 u * restProduct units) =
          (fun units => restProduct units * first.2 u) from
        funext (fun units => mul_comm _ _)]
      rw [sample_mul_const, ih, mul_comm]
    rw [h, row_mul_const]

theorem observed_pairs_and_labels (u : FiniteUnit) (l : Link) :
    (recordOf u).cohort = u.cohort ∧
    (recordOf u).covariate = u.covariate ∧
    ((∃ a b : ℚ, (recordOf u).values (previous l) = some a ∧
      (recordOf u).values (current l) = some b ∧ b - a = trend l u.shocks) ↔
      pairObserved u.early l = true) := by
  refine ⟨rfl, rfl, ?_⟩
  rcases u with ⟨c, early, x, shocks⟩
  cases l <;> cases early <;>
    simp [recordOf, pairObserved, observes, current, previous, trend, Y]

theorem identifiable_group_share :
    mixtureExpect (fun c r x u => G (recordOf ⟨c, r, x, u⟩).cohort) = 1 / 3 := by
  rw [mixture_is_population]
  norm_num [recordOf, G, expect, noiseExpect, designExpect, cohortSum, twoSum,
    designMass, patternProbability, earlyProbability, indicator]

end ChainedDID

#print axioms ChainedDID.expect_mul_const
#print axioms ChainedDID.row_mul_const
#print axioms ChainedDID.row_law
#print axioms ChainedDID.twoSum_nonnegative
#print axioms ChainedDID.row_nonnegative
#print axioms ChainedDID.sample_normalized
#print axioms ChainedDID.sample_nonnegative
#print axioms ChainedDID.sample_mul_const
#print axioms ChainedDID.independent_draws
#print axioms ChainedDID.observed_pairs_and_labels
#print axioms ChainedDID.identifiable_group_share
