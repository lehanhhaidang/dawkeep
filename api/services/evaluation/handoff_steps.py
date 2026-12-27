"""What each kind of workflow step does, for someone who has to build it without Dawkeep (spec EX-01).

One entry per step type. A test fails when a type has none, so that a new step cannot be handed over unexplained.
"""

from collections.abc import Mapping

from enums.evaluation import CheckKind, MetricName
from enums.workflows import NodeType

STEP_NOTES: Mapping[NodeType, str] = {
    NodeType.START: "Where a run begins. Its settings say what starts it and what it receives.",
    NodeType.END: "Ends the run and names its outputs.",
    NodeType.LLM: "One model call. With a schema, the answer must be JSON of that shape; anything else is a failure.",
    NodeType.AGENT: "A model that may call tools several times before it answers.",
    NodeType.KNOWLEDGE: "Searches the named knowledge bases and gives the passages, best first. No model writes here.",
    NodeType.TOOL: "Calls one tool with fixed arguments.",
    NodeType.REPLY: "Sends a text to the person who is chatting.",
    NodeType.SWITCH: "Sends each item to the first rule it meets, or to `fallback` when it meets none.",
    NodeType.CONDITION: "Goes on at `true` or `false`.",
    NodeType.FOR_EACH: "Runs its inner steps once per item of a list, one item after the other, and collects results.",
    NodeType.LOOP: "Repeats its inner steps until a condition holds or a number of rounds is reached.",
    NodeType.EXECUTE_WORKFLOW: "Runs another workflow in a fixed version and waits for its outputs.",
    NodeType.WAIT: "Waits for a time without holding a worker.",
    NodeType.ASK: "Asks an admin and waits for the answer, for up to days.",
    NodeType.STOP_ERROR: "Ends the run as failed, with a code and a message.",
    NodeType.NO_OP: "Does nothing. It only joins or labels paths.",
    NodeType.TEMPLATE: "Fills variables into a text.",
    NodeType.EDIT_FIELDS: "Sets, renames, or removes fields of each item.",
    NodeType.DATE_TIME: "Calculates with or formats dates.",
    NodeType.SPLIT_OUT: "Turns a list inside an item into items of their own.",
    NodeType.AGGREGATE: "Gathers a field of all items into one list.",
    NodeType.SORT: "Sorts the items.",
    NodeType.LIMIT: "Keeps only the first or last items.",
    NodeType.REMOVE_DUPLICATES: "Drops items seen before, in this run or in earlier runs. The latter needs storage.",
    NodeType.SUMMARIZE: "Counts, sums, or averages items by group.",
    NodeType.MERGE: "Joins two lists of items.",
    NodeType.COMPARE_DATASETS: "Splits two lists into only in A, only in B, same, and different.",
    NodeType.FILTER: "Keeps the items that meet the rules.",
    NodeType.CODE: "Runs Python in a sandbox without network. Never run such code inside your own process.",
    NodeType.HTML: "Reads values out of HTML, or builds HTML.",
    NodeType.MARKDOWN: "Converts between Markdown and HTML.",
    NodeType.XML: "Converts between XML and JSON.",
    NodeType.HTTP_REQUEST: "Calls an address. Dawkeep refuses internal addresses; keep that rule when users choose it.",
    NodeType.RESPOND_TO_WEBHOOK: "Answers the caller of the webhook that started the run.",
    NodeType.EXTRACT_FROM_FILE: "Reads rows or text out of a file.",
    NodeType.CONVERT_TO_FILE: "Writes items into a file.",
    NodeType.DATA_TABLE: "Reads or writes rows of a table that is kept between runs.",
    NodeType.COMPRESSION: "Packs or unpacks an archive, with limits on the unpacked size.",
    NodeType.RSS_FEED_READ: "Reads a feed.",
    NodeType.SEND: "Sends a message through a connected chat app.",
    NodeType.COINGECKO: "Asks CoinGecko.",
    NodeType.QUICKCHART: "Draws a chart with QuickChart.",
    NodeType.NOTION: "Reads or writes Notion.",
    NodeType.X: "Reads or writes X.",
    NodeType.GOOGLE_SHEETS: "Reads or writes Google Sheets.",
    NodeType.GMAIL: "Reads or sends mail with Gmail.",
}

METRIC_NOTES: Mapping[MetricName, str] = {
    MetricName.FAITHFULNESS: "is every statement of the answer supported by the passages found? By a judge.",
    MetricName.ANSWER_RELEVANCY: "does the answer address the question? By a judge.",
    MetricName.ANSWER_CORRECTNESS: "does the answer state the same facts as the expected answer? By a judge.",
    MetricName.SEMANTIC_SIMILARITY: "how close is the answer's meaning to the expected answer? By embeddings.",
    MetricName.CONTEXT_PRECISION: "are the useful passages ranked above the others? By a judge.",
    MetricName.CONTEXT_RECALL: "do the passages cover the expected answer? By a judge.",
    MetricName.CONTEXT_RELEVANCE: "are the passages about the question? By a judge.",
}

CHECK_NOTES: Mapping[CheckKind, str] = {
    CheckKind.MUST_CONTAIN: "the answer has every text the question lists. Case does not matter.",
    CheckKind.CONTAINS: "the answer has this text. Case does not matter.",
    CheckKind.NOT_CONTAINS: "the answer does not have this text. Case does not matter.",
    CheckKind.EQUALS_EXPECTED: "the answer is the expected answer, except for case and spaces.",
    CheckKind.JSON: "the whole answer is JSON, and fits the schema if one was given.",
    CheckKind.MAX_SECONDS: "the answer took at most this many seconds.",
    CheckKind.MAX_TOKENS: "the answer used at most this many tokens, in and out.",
    CheckKind.FOUND_DOCUMENTS: "every document the question expects is among the passages found.",
    CheckKind.STEP_GIVES: "this value of this step is the label the question expects.",
}
