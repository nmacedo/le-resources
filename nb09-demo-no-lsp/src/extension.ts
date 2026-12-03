import * as vscode from "vscode";
import { spawn } from "node:child_process";
import { setTimeout, clearTimeout } from "node:timers";

// Records emitted by the shared Python/Lark front end. Source positions are one-based.
interface PythonDiagnostic {
  message: string;
  phase: string;
  code: string;
  line: number;
  column: number;
  end_line: number;
  end_column: number;
  severity: string;
}

// A symbol has a full declaration range and a narrower name selection range.
interface PythonSymbol {
  name: string;
  line: number;
  column: number;
  end_line: number;
  end_column: number;
  name_line: number;
  name_column: number;
  name_end_line: number;
  name_end_column: number;
}

const languageId = "toy";

/** Register diagnostics and document symbols directly through the VS Code API. */
export function activate(context: vscode.ExtensionContext) {
  const diagnostics = vscode.languages.createDiagnosticCollection(languageId);
  const pending = new Map<string, ReturnType<typeof setTimeout>>();
  context.subscriptions.push(diagnostics);

  // Debounce edits so each keystroke does not launch a new Python process.
  function scheduleAnalysis(document: vscode.TextDocument) {
    if (document.languageId !== languageId) return;

    const uri = document.uri.toString();
    const oldTimer = pending.get(uri);
    if (oldTimer) clearTimeout(oldTimer);

    pending.set(uri, setTimeout(() => {
      pending.delete(uri);
      analyzeDocument(document, context, diagnostics);
    }, 200));
  }

  context.subscriptions.push(
    vscode.workspace.onDidOpenTextDocument(scheduleAnalysis),
    vscode.workspace.onDidChangeTextDocument(event => scheduleAnalysis(event.document)),
    vscode.workspace.onDidCloseTextDocument(document => {
      const uri = document.uri.toString();
      const timer = pending.get(uri);
      if (timer) clearTimeout(timer);
      pending.delete(uri);
      diagnostics.delete(document.uri);
    }),
    vscode.languages.registerDocumentSymbolProvider(languageId, {
      provideDocumentSymbols: document => outlineSymbols(document, context),
    }),
  );

  for (const document of vscode.workspace.textDocuments) {
    scheduleAnalysis(document);
  }
}

// Both editor features use the same one-shot protocol: text in, JSON out.
function runAnalyzer(document: vscode.TextDocument, context: vscode.ExtensionContext, args: string[] = []): Promise<string> {
  const pythonPath = vscode.workspace.getConfiguration("nb09").get<string>("pythonPath", "python3");
  const analyzerPath = context.asAbsolutePath("core/frontend.py");
  return new Promise((resolve, reject) => {
    const process = spawn(pythonPath, [analyzerPath, ...args]);
    let stdout = "";
    let stderr = "";
    process.stdout.setEncoding("utf8").on("data", chunk => stdout += chunk);
    process.stderr.setEncoding("utf8").on("data", chunk => stderr += chunk);
    process.on("error", reject);
    process.on("close", code => code === 0
      ? resolve(stdout)
      : reject(new Error(stderr || `Analyzer exited with code ${code}`)));
    process.stdin.end(document.getText());
  });
}

/** Ask Python for declarations and convert them to VS Code document symbols. */
async function outlineSymbols(document: vscode.TextDocument, context: vscode.ExtensionContext): Promise<vscode.DocumentSymbol[]> {
  const version = document.version;
  try {
    const items = JSON.parse(await runAnalyzer(document, context, ["--symbols"])) as PythonSymbol[];
    if (document.isClosed || document.version !== version) return [];
    return items.map(item => new vscode.DocumentSymbol(
      item.name, "int", vscode.SymbolKind.Variable,
      new vscode.Range(item.line - 1, item.column - 1, item.end_line - 1, item.end_column - 1),
      new vscode.Range(item.name_line - 1, item.name_column - 1,
        item.name_end_line - 1, item.name_end_column - 1),
    ));
  } catch {
    return [];
  }
}

/** Run lexical, syntactic, and semantic checks and publish their diagnostics. */
async function analyzeDocument(document: vscode.TextDocument, context: vscode.ExtensionContext, collection: vscode.DiagnosticCollection) {
  const version = document.version;
  try {
    const items = JSON.parse(await runAnalyzer(document, context)) as PythonDiagnostic[];
    if (document.isClosed || document.version !== version) return;
    const converted = items.map(item => {
      const start = new vscode.Position(item.line - 1, item.column - 1);
      const end = new vscode.Position(item.end_line - 1, item.end_column - 1);
      const diagnostic = new vscode.Diagnostic(
        new vscode.Range(start, end),
        item.message,
        item.severity === "warning" ? vscode.DiagnosticSeverity.Warning : vscode.DiagnosticSeverity.Error,
      );
      diagnostic.source = `NB09 ${item.phase}`;
      diagnostic.code = item.code;
      return diagnostic;
    });
    collection.set(document.uri, converted);
  } catch (error) {
    vscode.window.showErrorMessage(`NB09 analyzer failed: ${String(error)}`);
  }
}
