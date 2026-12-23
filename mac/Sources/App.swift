import AppKit
import Network
import WebKit

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    private let outside: Outside
    private var web: WKWebView!, bridge: Bridge!

    init(_ outside: Outside) { self.outside = outside }

    func applicationDidFinishLaunching(_ note: Notification) {
        Messages.sweep(outside.temporary)
        bridge = Bridge(outside)
        let settings = WKWebViewConfiguration()
        settings.websiteDataStore = .nonPersistent()        // no cookies, no cache, nothing written
        if #available(macOS 14, *) { settings.websiteDataStore.proxyConfigurations = [Self.nowhere] }
        settings.setURLSchemeHandler(bridge, forURLScheme: Bridge.scheme)
        settings.userContentController.addScriptMessageHandler(bridge, contentWorld: .page, name: "mac")
        let script = try! String(contentsOf: Bundle.main.resourceURL!.appendingPathComponent("everyframe.js"), encoding: .utf8)
        settings.userContentController.addUserScript(WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: false))

        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1180, height: 800), configuration: settings)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsLinkPreview = false                       // a preview is loaded by macOS, outside our locks
        web.autoresizingMask = [.width, .height]
        outside.open(web)
        closeNetwork { [web] in web!.load(URLRequest(url: URL(string: Bridge.origin + "index.html")!)) }
    }

    /// Everything WebKit would connect to has to go through this proxy, and there is none: 127.0.0.1 is this Mac, and nothing answers
    /// at port 1. It is the only lock that also holds for a click on a link: there WebKit looks up the name and connects before it asks
    /// the app, whatever the rules below say. macOS 13 cannot do this; there everyframe.js stops the click.
    @available(macOS 14, *)
    private static var nowhere: ProxyConfiguration {
        var proxy = ProxyConfiguration(httpCONNECTProxy: .hostPort(host: "127.0.0.1", port: 1))
        proxy.allowFailover = false                         // never around it
        return proxy
    }

    /// The app has no code that opens a connection, and the pages have a policy that allows none. With this
    /// WebKit also drops every request that is not for our own bundled files.
    private func closeNetwork(then go: @escaping () -> Void) {
        let ours = [Bridge.scheme, "blob", "data", "about"].map { #"{"trigger":{"url-filter":"^\#($0):"},"action":{"type":"ignore-previous-rules"}}"# }
        let rules = "[" + ([#"{"trigger":{"url-filter":".*"},"action":{"type":"block"}}"#] + ours).joined(separator: ",") + "]"
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("rules-" + UUID().uuidString)
        WKContentRuleListStore(url: folder).compileContentRuleList(forIdentifier: "offline", encodedContentRuleList: rules) { [web] list, error in
            guard let list else { fatalError("offline rules: \(String(describing: error))") }      // never run without them
            web!.configuration.userContentController.add(list)
            try? FileManager.default.removeItem(at: folder)
            go()
        }
    }

    // MARK: WebKit

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = action.request.url, ours = url?.scheme == Bridge.scheme || (url?.scheme == "about" && action.targetFrame?.isMainFrame == false)
        decisionHandler(ours && !action.shouldPerformDownload ? .allow : .cancel)
    }

    /// Memory ran out, most likely. Start over with an explanation instead of a white window.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        webView.load(URLRequest(url: URL(string: Bridge.origin + "index.html?memory")!))
        outside.pageDied()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationSupportsSecureRestorableState(_ app: NSApplication) -> Bool { true }
}
