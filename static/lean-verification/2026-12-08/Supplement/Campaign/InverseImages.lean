import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Analysis.SpecificLimits.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Convert

namespace InverseImages

noncomputable section

open Filter Topology

def poly (x : ℝ) : ℝ := x^4 + x^2 + x^3 - x
def F (x : ℝ) : ℝ × ℝ := (x^2, poly x)
def perturb (n : ℕ) : ℝ := 1 - 1 / ((n : ℝ) + 2)

def lower {X : Type*} [MetricSpace X] (A : ℕ → Set X) : Set X :=
  {x | ∀ ε > (0 : ℝ), ∃ N : ℕ, ∀ n ≥ N, ∃ y ∈ A n, dist y x < ε}
def upper {X : Type*} [MetricSpace X] (A : ℕ → Set X) : Set X :=
  {x | ∀ ε > (0 : ℝ), ∀ N : ℕ, ∃ n ≥ N, ∃ y ∈ A n, dist y x < ε}
def PK {X : Type*} [MetricSpace X] (A : ℕ → Set X) (L : Set X) :=
  lower A = L ∧ upper A = L

lemma pk_singleton {X : Type*} [MetricSpace X] {u : ℕ → X} {x : X}
    (h : Tendsto u atTop (𝓝 x)) : PK (fun n => {u n}) {x} := by
  have low : x ∈ lower (fun n => {u n}) := by
    intro ε he
    obtain ⟨N,hN⟩ := Metric.tendsto_atTop.mp h ε he
    exact ⟨N, fun n hn => ⟨u n,rfl,hN n hn⟩⟩
  have incl : lower (fun n => {u n}) ⊆ upper (fun n => {u n}) := by
    intro z hz ε he N
    obtain ⟨M,hM⟩ := hz ε he
    exact ⟨max M N,le_max_right _ _,hM _ (le_max_left _ _)⟩
  have excludes : upper (fun n => {u n}) ⊆ {x} := by
    intro z hz
    change z = x
    by_contra hn
    have hd : 0 < dist z x := dist_pos.mpr hn
    obtain ⟨N,hN⟩ := Metric.tendsto_atTop.mp h (dist z x / 2) (by positivity)
    obtain ⟨n,hnN,y,hy,hdy⟩ := hz (dist z x / 2) (by positivity) N
    change y = u n at hy
    subst y
    rw [dist_comm] at hdy
    linarith [dist_triangle z (u n) x,hN n hnN]
  exact ⟨Set.Subset.antisymm (fun _ hz => excludes (incl hz)) (by simpa using low),
    Set.Subset.antisymm excludes (by simpa using incl low)⟩

lemma perturb_inside (n : ℕ) : 0 < perturb n ∧ perturb n < 1 := by
  have hd : (1 : ℝ) < (n : ℝ) + 2 := by linarith [Nat.cast_nonneg (α := ℝ) n]
  unfold perturb
  constructor
  · linarith [(div_lt_iff₀ (show 0 < (n : ℝ) + 2 by positivity)).mpr
      (show (1 : ℝ) < 1 * ((n : ℝ) + 2) by linarith)]
  · linarith [show 0 < (1 : ℝ) / ((n : ℝ) + 2) by positivity]

lemma exact_fiber {x z : ℝ} (hx : 0 < x) (hu : x < 1) (h : F z = F x) : z = x := by
  have h₁ : z^2 = x^2 := congrArg Prod.fst h
  have h₂ : poly z = poly x := congrArg Prod.snd h
  rcases mul_eq_zero.mp (show (z-x)*(z+x) = 0 by nlinarith) with he | he
  · linarith
  · have hz : z = -x := by linarith
    subst z
    have hno : 2*x*(x-1)*(x+1) < 0 := by
      exact mul_neg_of_neg_of_pos (mul_neg_of_pos_of_neg (by positivity) (by linarith)) (by positivity)
    unfold poly at h₂
    nlinarith

theorem continuous_inverse_image_failure :
    Continuous F ∧
    PK (fun n => {F (perturb n)}) {F 1} ∧
    ¬ PK (fun n => F ⁻¹' {F (perturb n)}) (F ⁻¹' {F 1}) := by
  have hF : Continuous F := by unfold F poly; fun_prop
  have hrec : Tendsto (fun n : ℕ => (1 : ℝ) / ((n : ℝ) + 2)) atTop (𝓝 0) := by
    have h := (tendsto_add_atTop_iff_nat 1).2
      (tendsto_one_div_add_atTop_nhds_zero_nat (𝕜 := ℝ))
    have heq : (fun n : ℕ => (1 : ℝ) / ((n : ℝ) + 2)) =
        (fun n : ℕ => (1 : ℝ) / (((n + 1 : ℕ) : ℝ) + 1)) := by
      funext n
      push_cast; ring
    rw [heq]
    exact h
  have hpert : Tendsto perturb atTop (𝓝 1) := by
    have ht : Tendsto (fun n : ℕ => 1 - 1 / ((n : ℝ) + 2)) atTop (𝓝 ((1 : ℝ)-0)) :=
      (tendsto_const_nhds (x := (1 : ℝ))).sub hrec
    change Tendsto (fun n : ℕ => 1 - 1 / ((n : ℝ) + 2)) atTop (𝓝 1)
    simpa only [sub_zero] using ht
  refine ⟨hF,pk_singleton (hF.continuousAt.tendsto.comp hpert),?_⟩
  intro h
  have hm : (-1 : ℝ) ∈ F ⁻¹' {F 1} := by
    change F (-1) = F 1
    norm_num [F,poly]
  rw [← h.1] at hm
  obtain ⟨N,hN⟩ := hm 1 (by norm_num)
  obtain ⟨y,hy,hd⟩ := hN N le_rfl
  change F y = F (perturb N) at hy
  rw [exact_fiber (perturb_inside N).1 (perturb_inside N).2 hy, Real.dist_eq,
    abs_of_nonneg (by linarith [(perturb_inside N).1])] at hd
  linarith [(perturb_inside N).1]

end

end InverseImages

#print axioms InverseImages.pk_singleton
#print axioms InverseImages.perturb_inside
#print axioms InverseImages.exact_fiber
#print axioms InverseImages.continuous_inverse_image_failure
