import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Algebra.BigOperators.Fin

namespace NoisyStationaryOrbit

noncomputable section

def contributionAtTruth (r noise : ℝ) : ℝ := -noise*r/(r+r)
def observed (r noise : ℝ) : ℝ := r+r+noise
def firstCutoff (noise normTruth : ℝ) (m : ℕ) (c₁ : ℝ) :=
  c₁*Real.sqrt (noise^2+(-noise)^2)/(Real.sqrt (m:ℝ)*normTruth)
def orbit (a b noise step : ℝ) (n : ℕ) : ℝ :=
  Nat.rec 1 (fun _ z => z - step*(contributionAtTruth a noise + contributionAtTruth b (-noise))) n

theorem scalar_noisy_orbit_stays_below_case_one_cutoff
    (a b ε step c₁ : ℝ) (ha : 0 < a) (hb : 0 < b) (he : 0 < ε)
    (small : ε < b+b) (hc : 0 < c₁) (m : ℕ) (hm : 2 ≤ m) :
    0 < observed a ε ∧ 0 < observed b (-ε) ∧
    contributionAtTruth a ε + contributionAtTruth b (-ε) = 0 ∧
    (∀ n, orbit a b ε step n=1) ∧
    0 < firstCutoff ε 1 m c₁ := by
  have hzero : contributionAtTruth a ε + contributionAtTruth b (-ε) = 0 := by
    unfold contributionAtTruth
    field_simp [ne_of_gt (show 0 < a+a by positivity),ne_of_gt (show 0 < b+b by positivity)]
    ring
  refine ⟨by unfold observed; linarith,by unfold observed; linarith,hzero,?_,?_⟩
  · intro n
    induction n with
    | zero => rfl
    | succ n ih => simpa [orbit,hzero] using ih
  · unfold firstCutoff
    have hm' : 0 < (m : ℝ) := by exact_mod_cast (show 0 < m by omega)
    positivity

theorem arbitrarily_small_nonzero_noise_witness
    (a b budget step c₁ : ℝ) (ha : 0 < a) (hb : 0 < b) (hbudget : 0 < budget)
    (hc : 0 < c₁) (m : ℕ) (hm : 2 ≤ m) :
    ∃ noise : ℝ, 0 < noise ∧ Real.sqrt (noise^2+(-noise)^2) < budget ∧
      0 < observed a noise ∧ 0 < observed b (-noise) ∧
      (∀ r : ℝ, 0 < r → contributionAtTruth r 0 = 0) ∧
      (∀ n, orbit a b noise step n=1 ∧ |orbit a b noise step n-1| < firstCutoff noise 1 m c₁) := by
  let noise := min (b/2) (budget/4)
  have hpos : 0 < noise := lt_min (by positivity) (by positivity)
  have hsmall : noise < b+b := lt_of_le_of_lt (min_le_left _ _) (by linarith)
  have hbudget' : noise ≤ budget/4 := min_le_right _ _
  have hnorm : Real.sqrt (noise^2+(-noise)^2) < budget := by
    apply (Real.sqrt_lt (by positivity) hbudget.le).2
    nlinarith [mul_nonneg (show 0 ≤ budget/4-noise by linarith)
      (show 0 ≤ budget/4+noise by linarith),sq_pos_of_ne_zero hbudget.ne']
  obtain ⟨ha',hb',_,hn,hcut⟩ :=
    scalar_noisy_orbit_stays_below_case_one_cutoff a b noise step c₁ ha hb hpos hsmall hc m hm
  refine ⟨noise,hpos,hnorm,ha',hb',fun r _ => by simp [contributionAtTruth],?_⟩
  intro n
  exact ⟨hn n,by simpa [hn n] using hcut⟩

def scalarRowGradient (r e z : ℝ) : ℝ :=
  (1 - observed r e/(r*z^2+r))*r*z
def gradient (a b noise : ℝ) (remaining : List ℝ) (z : ℝ) : ℝ :=
  (scalarRowGradient a noise z + scalarRowGradient b (-noise) z +
    (remaining.map (fun r => scalarRowGradient r 0 z)).sum)/(remaining.length+2)
def actualRun (f : ℝ → ℝ) (step : ℝ) : ℕ → ℝ
  | 0 => 1
  | n+1 => let z := actualRun f step n; z-step*f z

lemma actual_scalar_gradient_at_truth (r noise : ℝ) (hr : 0 < r) :
    scalarRowGradient r noise 1 = contributionAtTruth r noise := by
  unfold scalarRowGradient observed contributionAtTruth
  norm_num
  field_simp [ne_of_gt (show 0 < r+r by positivity)]
  ring

theorem nonlinear_iterations_can_stay_in_case_two
    (a b noise step c₁ : ℝ) (remaining : List ℝ) (ha : 0 < a) (hb : 0 < b)
    (hrows : ∀ r ∈ remaining, 0 < r) (hn : 0 < noise)
    (small : noise < b+b) (hc : 0 < c₁) :
    0 < observed a noise ∧ 0 < observed b (-noise) ∧
    gradient a b noise remaining 1 = 0 ∧
    ∀ n, actualRun (gradient a b noise remaining) step n = 1 ∧
      |actualRun (gradient a b noise remaining) step n - 1| <
        firstCutoff noise 1 (remaining.length+2) c₁ := by
  obtain ⟨hma,hmb,hzero,_,hcut⟩ :=
    scalar_noisy_orbit_stays_below_case_one_cutoff a b noise step c₁ ha hb hn small hc
      (remaining.length+2) (by omega)
  have hsum : (remaining.map (fun r => scalarRowGradient r 0 1)).sum = 0 := by
    apply List.sum_eq_zero
    intro x hx
    obtain ⟨r,hr,rfl⟩ := List.mem_map.mp hx
    rw [actual_scalar_gradient_at_truth r 0 (hrows r hr)]
    simp [contributionAtTruth]
  have hf : gradient a b noise remaining 1 = 0 := by
    unfold gradient
    rw [actual_scalar_gradient_at_truth _ _ ha,actual_scalar_gradient_at_truth _ _ hb,hzero,hsum]
    norm_num
  refine ⟨hma,hmb,hf,?_⟩
  have visits : ∀ n, actualRun (gradient a b noise remaining) step n = 1 := by
    intro n
    induction n with
    | zero => rfl
    | succ n ih => simp [actualRun,ih,hf]
  exact fun n => ⟨visits n,by simpa [visits n] using hcut⟩

end

end NoisyStationaryOrbit

#print axioms NoisyStationaryOrbit.scalar_noisy_orbit_stays_below_case_one_cutoff

#print axioms NoisyStationaryOrbit.arbitrarily_small_nonzero_noise_witness

#print axioms NoisyStationaryOrbit.actual_scalar_gradient_at_truth
#print axioms NoisyStationaryOrbit.nonlinear_iterations_can_stay_in_case_two
