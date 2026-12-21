import UIKit
import Capacitor

/// "Share to VidhiSangh" on iPhone (iOS 1.0.7, 21 Dec 2026). The Share Extension (ShareExtension/
/// ShareViewController.swift) writes what was shared into the App Group container; this plugin hands it to
/// the web app the same way Android's ShareInboxPlugin.java does: `take()` returns
/// `{ subject, text, files: [{ mime, data (base64) }] }` once, and `shareReceived` fires when the app comes to
/// the front with something waiting. The web side is `core/platform/share-inbox.ts`.
@objc(ShareInboxPlugin)
public class ShareInboxPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "ShareInboxPlugin"
    public let jsName = "ShareInbox"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "take", returnType: CAPPluginReturnPromise),
    ]

    static let appGroup = "group.com.vidhisangh.app"

    override public func load() {
        NotificationCenter.default.addObserver(self, selector: #selector(becameActive),
                                               name: UIApplication.didBecomeActiveNotification, object: nil)
    }

    @objc private func becameActive() {
        if ShareInboxPlugin.inbox().map({ FileManager.default.fileExists(atPath: $0.appendingPathComponent("item.json").path) }) == true {
            notifyListeners("shareReceived", data: [:])
        }
    }

    static func inbox() -> URL? {
        FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroup)?.appendingPathComponent("ShareInbox", isDirectory: true)
    }

    @objc func take(_ call: CAPPluginCall) {
        guard let dir = ShareInboxPlugin.inbox(),
              let raw = try? Data(contentsOf: dir.appendingPathComponent("item.json")),
              let item = try? JSONSerialization.jsonObject(with: raw) as? [String: Any] else {
            call.resolve([:])
            return
        }
        var files: [[String: String]] = []
        for f in (item["files"] as? [[String: String]]) ?? [] {
            guard let name = f["name"], let mime = f["mime"],
                  let data = try? Data(contentsOf: dir.appendingPathComponent(name)) else { continue }
            files.append(["mime": mime, "data": data.base64EncodedString()])
        }
        try? FileManager.default.removeItem(at: dir)  // handed over once
        call.resolve([
            "subject": item["subject"] as? String ?? "",
            "text": item["text"] as? String ?? "",
            "files": files,
        ])
    }
}

/// The app's web view controller: Capacitor's, with the app's own plugins registered.
class VidhiSanghBridgeViewController: CAPBridgeViewController {
    override open func capacitorDidLoad() {
        bridge?.registerPluginInstance(ShareInboxPlugin())
    }
}
