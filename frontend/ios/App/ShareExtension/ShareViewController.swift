import UIKit
import ImageIO
import UniformTypeIdentifiers

/// "Share to VidhiSangh" from any app's share sheet (iOS 1.0.7, 21 Dec 2026).
/// Takes text, one link and up to four photos, leaves them in the App Group container
/// (`ShareInbox/item.json` + `img-N.jpg`) and brings VidhiSangh to the front, where
/// ShareInboxPlugin hands them to the post sheet. If the app cannot be opened from here,
/// the member is told to open it: the item waits there.
final class ShareViewController: UIViewController {
    private static let appGroup = "group.com.vidhisangh.app"
    private static let maxPhotos = 4
    private static let maxSide: CGFloat = 2048   // a post photo does not need more; keeps memory low

    private let label = UILabel()
    private let done = UIButton(type: .system)

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor.black.withAlphaComponent(0.25)
        let card = UIView()
        card.backgroundColor = .systemBackground
        card.layer.cornerRadius = 16
        card.translatesAutoresizingMaskIntoConstraints = false
        label.text = "Adding to VidhiSangh…"
        label.numberOfLines = 0
        label.textAlignment = .center
        label.font = .preferredFont(forTextStyle: .body)
        done.setTitle("Done", for: .normal)
        done.titleLabel?.font = .preferredFont(forTextStyle: .headline)
        done.isHidden = true
        done.addTarget(self, action: #selector(finish), for: .touchUpInside)
        let stack = UIStackView(arrangedSubviews: [label, done])
        stack.axis = .vertical
        stack.spacing = 12
        stack.translatesAutoresizingMaskIntoConstraints = false
        card.addSubview(stack)
        view.addSubview(card)
        NSLayoutConstraint.activate([
            card.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            card.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            card.widthAnchor.constraint(equalToConstant: 280),
            stack.topAnchor.constraint(equalTo: card.topAnchor, constant: 24),
            stack.bottomAnchor.constraint(equalTo: card.bottomAnchor, constant: -20),
            stack.leadingAnchor.constraint(equalTo: card.leadingAnchor, constant: 20),
            stack.trailingAnchor.constraint(equalTo: card.trailingAnchor, constant: -20),
        ])
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        collect { [weak self] subject, texts, photos in
            guard let self else { return }
            guard self.save(subject: subject, text: texts.joined(separator: "\n"), photos: photos) else {
                self.show("Nothing here VidhiSangh can post. Share text, a link or photos.")
                return
            }
            if self.openApp() {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { self.finish() }
            } else {
                self.show("Saved. Open VidhiSangh to finish your post.")
            }
        }
    }

    private func show(_ message: String) {
        label.text = message
        done.isHidden = false
    }

    @objc private func finish() {
        extensionContext?.completeRequest(returningItems: nil, completionHandler: nil)
    }

    // MARK: - Reading what was shared

    private func collect(_ completion: @escaping (String, [String], [Data]) -> Void) {
        let items = (extensionContext?.inputItems as? [NSExtensionItem]) ?? []
        let subject = items.compactMap { $0.attributedTitle?.string }.first ?? ""
        var texts: [String] = []
        var links: [String] = []
        var photos: [Data] = []
        let lock = NSLock()
        let group = DispatchGroup()
        for item in items {
            if let body = item.attributedContentText?.string, !body.isEmpty { texts.append(body) }
            for provider in item.attachments ?? [] {
                if provider.hasItemConformingToTypeIdentifier(UTType.image.identifier) {
                    group.enter()
                    provider.loadItem(forTypeIdentifier: UTType.image.identifier, options: nil) { value, _ in
                        defer { group.leave() }
                        guard let jpeg = Self.jpeg(from: value) else { return }
                        lock.lock(); if photos.count < Self.maxPhotos { photos.append(jpeg) }; lock.unlock()
                    }
                } else if provider.hasItemConformingToTypeIdentifier(UTType.url.identifier) {
                    group.enter()
                    provider.loadItem(forTypeIdentifier: UTType.url.identifier, options: nil) { value, _ in
                        defer { group.leave() }
                        if let url = value as? URL, !url.isFileURL { lock.lock(); links.append(url.absoluteString); lock.unlock() }
                    }
                } else if provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier) {
                    group.enter()
                    provider.loadItem(forTypeIdentifier: UTType.plainText.identifier, options: nil) { value, _ in
                        defer { group.leave() }
                        if let text = value as? String { lock.lock(); texts.append(text); lock.unlock() }
                    }
                }
            }
        }
        group.notify(queue: .main) {
            // A link already quoted in the text is not repeated.
            var all = texts
            for link in links where !texts.contains(where: { $0.contains(link) }) { all.append(link) }
            completion(subject, all.filter { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }, photos)
        }
    }

    /// Any image the provider gives (a file, bytes or an image) as a JPEG no larger than `maxSide`.
    private static func jpeg(from value: NSSecureCoding?) -> Data? {
        var source: CGImageSource?
        if let url = value as? URL { source = CGImageSourceCreateWithURL(url as CFURL, nil) }
        else if let data = value as? Data { source = CGImageSourceCreateWithData(data as CFData, nil) }
        else if let image = value as? UIImage, let data = image.jpegData(compressionQuality: 0.9) {
            source = CGImageSourceCreateWithData(data as CFData, nil)
        }
        guard let src = source else { return nil }
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,   // keeps the photo the right way up
            kCGImageSourceThumbnailMaxPixelSize: maxSide,
        ]
        guard let cg = CGImageSourceCreateThumbnailAtIndex(src, 0, options as CFDictionary) else { return nil }
        return UIImage(cgImage: cg).jpegData(compressionQuality: 0.85)
    }

    // MARK: - Handing it to the app

    private func save(subject: String, text: String, photos: [Data]) -> Bool {
        guard !text.isEmpty || !photos.isEmpty,
              let base = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: Self.appGroup) else { return false }
        let dir = base.appendingPathComponent("ShareInbox", isDirectory: true)
        try? FileManager.default.removeItem(at: dir)   // only the newest share waits
        do {
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            var files: [[String: String]] = []
            for (i, photo) in photos.enumerated() {
                let name = "img-\(i + 1).jpg"
                try photo.write(to: dir.appendingPathComponent(name), options: .atomic)
                files.append(["name": name, "mime": "image/jpeg"])
            }
            let item: [String: Any] = ["subject": subject, "text": text, "files": files]
            try JSONSerialization.data(withJSONObject: item).write(to: dir.appendingPathComponent("item.json"), options: .atomic)
            return true
        } catch {
            return false
        }
    }

    /// Opens `vidhisangh://share`. Extensions have no `UIApplication.shared`; the application object is
    /// found on the responder chain and asked by selector, as share extensions commonly do.
    private func openApp() -> Bool {
        guard let url = NSURL(string: "vidhisangh://share") else { return false }
        let selector = NSSelectorFromString("openURL:options:completionHandler:")
        var responder: UIResponder? = self
        while let current = responder {
            if current is UIApplication, current.responds(to: selector) {
                typealias Open = @convention(c) (AnyObject, Selector, NSURL, NSDictionary, (@convention(block) (Bool) -> Void)?) -> Void
                let open = unsafeBitCast(current.method(for: selector), to: Open.self)
                open(current, selector, url, NSDictionary(), nil)
                return true
            }
            responder = current.next
        }
        return false
    }
}
