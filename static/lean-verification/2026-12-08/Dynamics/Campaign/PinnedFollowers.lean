import Mathlib.Analysis.Calculus.Deriv.Basic
import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith

namespace PinnedFollowers

noncomputable section
set_option maxHeartbeats 1500000

def alpha (x v : ℝ) := -x-v
def pinningTerm (a b : ℝ) := a-b
def estimatorDerivative (w y u gain epsilon : ℝ) := (y-w)/epsilon + gain*u

theorem printed_difference_controller_allows_static_nonconsensus :
    (∀ x y : ℝ, (3/2)*x^2 + x*y + y^2 ≥ 0) ∧
    (∀ x y : ℝ, (x≠0 ∨ y≠0) → 0 < (3/2)*x^2 + x*y + y^2) ∧
    (∀ x y : ℝ, (3*x+y)*y+(x+2*y)*(-x-y) = -x^2-y^2) ∧
    (∀ epsilon gain : ℝ, 0 < epsilon → pinningTerm (alpha 1 0) (alpha 1 0)=0 ∧
      estimatorDerivative 0 0 0 gain epsilon=0 ∧
      |(1:ℝ)-0|=1) := by
  have reform (x y : ℝ) : (3/2)*x^2+x*y+y^2=(5/4)*x^2+(y+x/2)^2 := by ring
  refine ⟨fun x y => by rw [reform]; positivity,?_,fun _ _ => by ring,?_⟩
  · intro x y h
    rw [reform]
    rcases h with hx | hy
    · exact add_pos_of_pos_of_nonneg (mul_pos (by norm_num) (sq_pos_of_ne_zero hx)) (sq_nonneg _)
    · by_cases hx : x=0
      · subst x
        simpa using sq_pos_of_ne_zero hy
      · exact add_pos_of_pos_of_nonneg (mul_pos (by norm_num) (sq_pos_of_ne_zero hx)) (sq_nonneg _)
  · intro epsilon gain _
    norm_num [pinningTerm,alpha,estimatorDerivative]

theorem printed_subproblem_stays_defined_with_constant_values :
    (∀ t : ℝ, HasDerivAt (fun _ : ℝ => (1:ℝ)) 0 t ∧
      HasDerivAt (fun _ : ℝ => (0:ℝ)) 0 t) ∧
    (∀ epsilon : ℝ, 0 < epsilon →
      estimatorDerivative 0 0 0 1 epsilon = 0 ∧
      pinningTerm (alpha 1 0) (alpha 1 0) = 0) := by
  refine ⟨fun t => ⟨hasDerivAt_const t (1:ℝ),hasDerivAt_const t (0:ℝ)⟩,?_⟩
  intro epsilon h
  obtain ⟨ha,hb,_⟩ := printed_difference_controller_allows_static_nonconsensus.2.2.2 epsilon 1 h
  exact ⟨hb,ha⟩

def followerPosition (_ : Bool) (_ : ℝ) : ℝ := 1
def followerVelocity (_ : Bool) (_ : ℝ) : ℝ := 0
def leaderPosition (_ : ℝ) : ℝ := 0
def followerLinks (_ _ : Bool) : ℝ := 0
def leaderPin (_ : Bool) : ℝ := 1
def componentAlpha (i : Bool) (t : ℝ) : ℝ :=
  -(leaderPin i)*(followerPosition i t-leaderPosition t)-followerVelocity i t
def componentInput (i : Bool) (t : ℝ) : ℝ :=
  (followerLinks i (!i)+leaderPin i)*(componentAlpha i t-componentAlpha (!i) t)

theorem two_pinned_followers_are_stationary_and_distinct_from_leader :
    (∀ i, 0 < leaderPin i ∧ followerLinks i (!i)=0) ∧
    (∀ i t, HasDerivAt (followerPosition i) (followerVelocity i t) t ∧
      HasDerivAt (followerVelocity i) (componentInput i t) t) ∧
    (∀ i t, componentAlpha i t = -1 ∧ componentInput i t = 0 ∧
      |followerPosition i t-leaderPosition t|=1) := by
  refine ⟨fun i => by norm_num [leaderPin,followerLinks],?_,?_⟩
  · intro i t
    refine ⟨hasDerivAt_const t (1:ℝ),?_⟩
    change HasDerivAt (fun _ : ℝ => 0) (componentInput i t) t
    simpa [followerVelocity,componentInput,componentAlpha,followerLinks,leaderPin,followerPosition,leaderPosition]
      using hasDerivAt_const t (0:ℝ)
  · intro i t
    norm_num [componentAlpha,componentInput,followerLinks,leaderPin,followerPosition,followerVelocity,leaderPosition]

end

end PinnedFollowers

#print axioms PinnedFollowers.printed_difference_controller_allows_static_nonconsensus

#print axioms PinnedFollowers.printed_subproblem_stays_defined_with_constant_values

#print axioms PinnedFollowers.two_pinned_followers_are_stationary_and_distinct_from_leader
