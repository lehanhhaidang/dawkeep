import { Suspense } from "react";
import { EvaluationPage } from "@/features/evaluation";

export default function Evaluation() {
  return (
    <Suspense>
      <EvaluationPage />
    </Suspense>
  );
}
