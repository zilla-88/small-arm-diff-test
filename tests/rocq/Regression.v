From Diff Require Import Harness.
Import ListNotations.
Open Scope Z_scope.
Set Printing Width 1000000.
Set Printing Depth 1000000.

(* Recorded native observations. Check membership, including every byte. *)
Definition base := [0;1;2;3;4;5;6;7;8;9;10;11;12;13;14;15;16;17;18;19;1342177280;21;22;23;24;25;26;27;28;29;30;1342177296;11;0;1;2;3;4;5;6;7;8;9;10;11;12;13;14;15;16;17;18;19;20;21;22;23;24;25;26;27;28;29;30;31].

Example observed_add_0 :
  (let xs := amend base [] in agrees [2332164128] xs 1%nat (0::1073742084::amend xs [(0%nat,3)])) = true.
Proof. vm_compute. reflexivity. Qed.

Example observed_stack_3 :
  (let xs := amend base [] in agrees [3506455551;2835381245;2831229927] xs 3%nat (0::1073742092::amend xs [(7%nat,29);(8%nat,30);(33%nat,29);(34%nat,0);(35%nat,0);(36%nat,0);(37%nat,0);(38%nat,0);(39%nat,0);(40%nat,0);(41%nat,30);(42%nat,0);(43%nat,0);(44%nat,0);(45%nat,0);(46%nat,0);(47%nat,0);(48%nat,0)])) = true.
Proof. vm_compute. reflexivity. Qed.

Example observed_load_4 :
  (let xs := amend base [] in agrees [4181722782] xs 1%nat (0::1073742084::amend xs [(30%nat,1084818905618843912)])) = true.
Proof. vm_compute. reflexivity. Qed.

Example observed_store_5 :
  (let xs := amend base [(3%nat,3735928559)] in agrees [3103788675] xs 1%nat (0::1073742084::amend xs [(45%nat,239);(46%nat,190);(47%nat,173);(48%nat,222)])) = true.
Proof. vm_compute. reflexivity. Qed.

Example observed_branch_6 :
  (let xs := amend base [] in agrees [3036676161;2432697410;3389128736] xs 3%nat (0::1073742092::amend xs [(0%nat,3)])) = true.
Proof. vm_compute. reflexivity. Qed.

Example observed_exclusive_7 :
  (let xs := amend base [] in agrees [3361734276;3355836034] xs 2%nat (0::1073742088::amend xs [(4%nat,506097522914230528);(5%nat,0);(33%nat,2);(34%nat,0);(35%nat,0);(36%nat,0);(37%nat,0);(38%nat,0);(39%nat,0);(40%nat,0)])) = true.
Proof. vm_compute. reflexivity. Qed.

Example observed_undefined_8 :
  (let xs := amend base [] in agrees [0] xs 1%nat (1::1073742080::amend xs [])) = true.
Proof. vm_compute. reflexivity. Qed.
