"use client";

import {
  keepPreviousData,
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect } from "react";

import {
  downloadHandoff,
  previewHandoffMutation,
  getEvaluationAnswerOptions,
  getEvaluationAnswerQueryKey,
  getEvaluationBoardOptions,
  getEvaluationBoardQueryKey,
  markEvaluationAnswerMutation,
  previewEvaluation,
  runEvaluationAgainMutation,
  type StartEvaluationBody,
  acceptQuestionSetMutation,
  addQuestionMutation,
  cancelEvaluationMutation,
  checkEvaluationWorkflowOptions,
  createEmptyQuestionSetMutation,
  deleteEvaluationMutation,
  deleteQuestionSetMutation,
  type EvaluationStatus,
  generateQuestionSetMutation,
  getAppKnowledgeOptions,
  getEvaluationOptions,
  getEvaluationQueryKey,
  getPromptOptions,
  getQuestionSetOptions,
  getQuestionSetQueryKey,
  listDocumentsOptions,
  listEmbeddingProvidersOptions,
  listEvaluationMetricsOptions,
  listEvaluationRowsOptions,
  listEvaluationRowsQueryKey,
  listEvaluationsOptions,
  listEvaluationsQueryKey,
  listKnowledgeBasesOptions,
  listQuestionSetsOptions,
  listQuestionSetsQueryKey,
  listWorkflowsOptions,
  listWorkflowVersionsOptions,
  removeQuestionMutation,
  renameQuestionSetMutation,
  replaceQuestionMutation,
  resumeEvaluationMutation,
  startEvaluationMutation,
  stopGeneratingQuestionsMutation,
  uploadQuestionSetMutation,
  type WorkflowFactsResponse,
} from "@/shared/api";
import { operationKeyPrefix } from "@/shared/query";

import type { VariantDraft } from "./evaluation-draft";

const POLL_MS = 4_000;
export const ROWS_PER_PAGE = 20;

export function isActive(status: EvaluationStatus): boolean {
  return status === "pending" || status === "running";
}

export function useMetrics() {
  return useQuery({ ...listEvaluationMetricsOptions(), staleTime: Infinity });
}

export function useEmbeddingProviders() {
  return useQuery(listEmbeddingProvidersOptions());
}

/** The chosen agent's prompts, to start a variant from. */
export function useAgentPrompt(appId: string | null) {
  return useQuery({
    ...getPromptOptions({ path: { app_id: appId ?? "" } }),
    enabled: appId !== null,
  });
}

export function useSearchableBases() {
  return useQuery(listKnowledgeBasesOptions());
}

export function useAskableWorkflows() {
  return useQuery(listWorkflowsOptions());
}

export function useVersions(workflowId: string | null) {
  return useQuery({
    ...listWorkflowVersionsOptions({ path: { workflow_id: workflowId ?? "" } }),
    enabled: workflowId !== null,
  });
}

function workflowFactsOptions(workflowId: string | null, version: number | null) {
  return {
    ...checkEvaluationWorkflowOptions({
      path: { workflow_id: workflowId ?? "" },
      query: { version },
    }),
    enabled: workflowId !== null,
    // A draft can have been changed on another page since.
    refetchOnMount: "always" as const,
    retry: false,
  };
}

/** How a workflow takes a question, and which of its steps write or wait for a person. */
export function useWorkflowFacts(workflowId: string | null, version: number | null) {
  return useQuery(workflowFactsOptions(workflowId, version));
}

/** The same for every workflow variant, by the variant's id; one that is not known yet is left out. */
export function useFactsOfVariants(
  variants: readonly VariantDraft[],
): Map<number, WorkflowFactsResponse> {
  const workflows = variants.filter((variant) => variant.kind === "workflow");
  const found = useQueries({
    queries: workflows.map((variant) => workflowFactsOptions(variant.workflowId, variant.version)),
  });
  return new Map(
    workflows.flatMap((variant, index) => {
      const data = found[index]?.data;
      return data ? [[variant.id, data] as const] : [];
    }),
  );
}

export function useQuestionSets(enabled = true) {
  return useQuery({
    ...listQuestionSetsOptions(),
    enabled,
    refetchInterval: (query) =>
      query.state.data?.some((set) => set.status === "generating") ? POLL_MS : false,
  });
}

export function useQuestionSet(setId: string) {
  return useQuery({
    ...getQuestionSetOptions({ path: { set_id: setId } }),
    refetchInterval: (query) => (query.state.data?.status === "generating" ? POLL_MS : false),
  });
}

/** The columns of the chosen cases that fill fields of a workflow; undefined until they are known. */
export function useInputColumns(setId: string | null): readonly string[] | undefined {
  const set = useQuery({
    ...getQuestionSetOptions({ path: { set_id: setId ?? "" } }),
    enabled: setId !== null,
  });
  return set.data?.input_columns;
}

/** The agent's knowledge bases that have their own documents; external ones keep no passages here. */
export function useAgentKnowledge(appId: string | null) {
  const linked = useQuery({
    ...getAppKnowledgeOptions({ path: { app_id: appId ?? "" } }),
    enabled: appId !== null,
  });
  const bases = useQuery({ ...listKnowledgeBasesOptions(), enabled: appId !== null });
  const ids = linked.data?.knowledge_base_ids;
  return {
    data: ids && bases.data?.filter((base) => ids.includes(base.id) && !base.external),
    error: linked.error ?? bases.error,
  };
}

/** Documents that can be asked about, of every given knowledge base. */
export function useReadyDocuments(baseIds: readonly string[]) {
  const lists = useQueries({
    queries: baseIds.map((kbId) => listDocumentsOptions({ path: { kb_id: kbId } })),
  });
  return {
    pending: lists.some((list) => list.isPending),
    items: lists
      .flatMap((list) => list.data ?? [])
      .filter((item) => item.enabled && item.status === "ready"),
  };
}

/** Every change of a set shows in the list and on its own page. */
function useRefreshQuestionSets() {
  const queryClient = useQueryClient();
  return async () => {
    const anySet = getQuestionSetQueryKey({ path: { set_id: "" } });
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: listQuestionSetsQueryKey() }),
      queryClient.invalidateQueries({ queryKey: operationKeyPrefix(anySet) }),
    ]);
  };
}

export function useCreateQuestionSet() {
  return useMutation({ ...createEmptyQuestionSetMutation(), onSuccess: useRefreshQuestionSets() });
}

export function useGenerateQuestions() {
  return useMutation({ ...generateQuestionSetMutation(), onSuccess: useRefreshQuestionSets() });
}

export function useStopGenerating() {
  return useMutation({ ...stopGeneratingQuestionsMutation(), onSuccess: useRefreshQuestionSets() });
}

export function useAcceptQuestionSet() {
  return useMutation({ ...acceptQuestionSetMutation(), onSuccess: useRefreshQuestionSets() });
}

export function useRenameQuestionSet() {
  return useMutation({ ...renameQuestionSetMutation(), onSuccess: useRefreshQuestionSets() });
}

export function useAddQuestion() {
  return useMutation({ ...addQuestionMutation(), onSuccess: useRefreshQuestionSets() });
}

export function useReplaceQuestion() {
  return useMutation({ ...replaceQuestionMutation(), onSuccess: useRefreshQuestionSets() });
}

export function useRemoveQuestion() {
  return useMutation({ ...removeQuestionMutation(), onSuccess: useRefreshQuestionSets() });
}

/** The API checks the file; the request check is off because the generated one takes a file for text and refuses it. */
export function useUploadQuestionSet() {
  return useMutation({
    ...uploadQuestionSetMutation({ requestValidator: undefined }),
    onSuccess: useRefreshQuestionSets(),
  });
}

/** Refreshes the list only: the page of the deleted set may still be open. */
export function useDeleteQuestionSet() {
  const queryClient = useQueryClient();
  return useMutation({
    ...deleteQuestionSetMutation(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: listQuestionSetsQueryKey() }),
  });
}

/** The newest evaluations, polled while one is running. */
export function useEvaluations() {
  return useQuery({
    ...listEvaluationsOptions(),
    refetchInterval: (query) =>
      query.state.data?.some((item) => isActive(item.status)) ? POLL_MS : false,
  });
}

export function useEvaluation(evaluationId: string) {
  return useQuery({
    ...getEvaluationOptions({ path: { evaluation_id: evaluationId } }),
    refetchInterval: (query) =>
      query.state.data && isActive(query.state.data.status) ? POLL_MS : false,
  });
}

/** One page of questions with their answers, polled while answers are still coming. */
export function useEvaluationRows(
  evaluationId: string,
  { page, failedCriteria, active }: { page: number; failedCriteria: boolean; active: boolean },
) {
  const rows = useQuery({
    ...listEvaluationRowsOptions({
      path: { evaluation_id: evaluationId },
      query: {
        offset: page * ROWS_PER_PAGE,
        limit: ROWS_PER_PAGE,
        failed_criteria: failedCriteria,
      },
    }),
    placeholderData: keepPreviousData,
    refetchInterval: active ? POLL_MS : false,
  });
  const { refetch } = rows;
  // Polling stops with the evaluation, so the last answers are read once more when it ends.
  useEffect(() => {
    if (!active) void refetch();
  }, [active, refetch]);
  return rows;
}

/** Where each approach goes wrong, polled while answers are still coming. */
export function useBoard(evaluationId: string, active: boolean) {
  const board = useQuery({
    ...getEvaluationBoardOptions({ path: { evaluation_id: evaluationId } }),
    refetchInterval: active ? POLL_MS : false,
  });
  const { refetch } = board;
  // As for the rows: read once more when it ends.
  useEffect(() => {
    if (!active) void refetch();
  }, [active, refetch]);
  return board;
}

export function useLookedAnswer(evaluationId: string, answerId: string | null) {
  return useQuery({
    ...getEvaluationAnswerOptions({
      path: { evaluation_id: evaluationId, answer_id: answerId ?? "" },
    }),
    enabled: answerId !== null,
  });
}

/** What is probably wrong with a setup; nothing while it is not complete or cannot start. */
export function useSetupWarnings(body: StartEvaluationBody | null) {
  return useQuery({
    queryKey: ["evaluation-setup-warnings", body],
    queryFn: async () => {
      if (!body) return [];
      const { data } = await previewEvaluation({ body, throwOnError: true });
      return data;
    },
    enabled: body !== null,
    retry: false,
    placeholderData: keepPreviousData,
  });
}

/** Every change of an evaluation shows in the list and on its own page. */
function useRefreshEvaluations() {
  const queryClient = useQueryClient();
  return async () => {
    const anyEvaluation = { path: { evaluation_id: "" } };
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: listEvaluationsQueryKey() }),
      queryClient.invalidateQueries({
        queryKey: operationKeyPrefix(getEvaluationQueryKey(anyEvaluation)),
      }),
      queryClient.invalidateQueries({
        queryKey: operationKeyPrefix(listEvaluationRowsQueryKey(anyEvaluation)),
      }),
      queryClient.invalidateQueries({
        queryKey: operationKeyPrefix(getEvaluationBoardQueryKey(anyEvaluation)),
      }),
      queryClient.invalidateQueries({
        queryKey: operationKeyPrefix(
          getEvaluationAnswerQueryKey({ path: { evaluation_id: "", answer_id: "" } }),
        ),
      }),
    ]);
  };
}

export function useStartEvaluation() {
  return useMutation({ ...startEvaluationMutation(), onSuccess: useRefreshEvaluations() });
}

export function useRunAgain() {
  return useMutation({ ...runEvaluationAgainMutation(), onSuccess: useRefreshEvaluations() });
}

export function useMarkAnswer() {
  return useMutation({ ...markEvaluationAnswerMutation(), onSuccess: useRefreshEvaluations() });
}

export function useCancelEvaluation() {
  return useMutation({ ...cancelEvaluationMutation(), onSuccess: useRefreshEvaluations() });
}

export function useResumeEvaluation() {
  return useMutation({ ...resumeEvaluationMutation(), onSuccess: useRefreshEvaluations() });
}

export function useDeleteEvaluation() {
  const queryClient = useQueryClient();
  return useMutation({
    ...deleteEvaluationMutation(),
    // The page of the deleted evaluation is still open here, so its own query is left alone.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: listEvaluationsQueryKey() }),
  });
}

export function usePreviewHandoff() {
  return useMutation(previewHandoffMutation());
}

export function useDownloadHandoff() {
  return useMutation({
    mutationFn: async (request: Pick<Parameters<typeof downloadHandoff>[0], "path" | "body">) => {
      const { data } = await downloadHandoff({ ...request, parseAs: "blob", throwOnError: true });
      return data as Blob;
    },
  });
}
