#!/usr/bin/env swift
import AppKit

// Generates RocketRank.iconset PNGs using native CoreGraphics/AppKit
let outDir = FileManager.default.currentDirectoryPath + "/Resources/RocketRank.iconset"
try? FileManager.default.removeItem(atPath: outDir)
try FileManager.default.createDirectory(atPath: outDir, withIntermediateDirectories: true)

let specs: [(String, Int)] = [
    ("icon_16x16.png", 16), ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32), ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128), ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256), ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512), ("icon_512x512@2x.png", 1024),
]

for (name, px) in specs {
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
        isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    )!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let rect = NSRect(x: 0, y: 0, width: px, height: px)
    let pad = CGFloat(px) * 0.08
    let bgRect = rect.insetBy(dx: pad, dy: pad)
    let path = NSBezierPath(roundedRect: bgRect, xRadius: CGFloat(px) * 0.21, yRadius: CGFloat(px) * 0.21)
    let grad = NSGradient(colors: [
        NSColor(red: 0.09, green: 0.36, blue: 0.96, alpha: 1.0),
        NSColor(red: 0.04, green: 0.72, blue: 0.88, alpha: 1.0),
    ])!
    grad.draw(in: path, angle: -45)

    // Subtle glossy ring
    NSColor.white.withAlphaComponent(0.18).setStroke()
    path.lineWidth = max(1, CGFloat(px) * 0.015)
    path.stroke()

    // Draw SF Symbol rocket.fill centered
    let symSize = CGFloat(px) * 0.46
    let cfg = NSImage.SymbolConfiguration(pointSize: symSize, weight: .semibold)
    if let img = NSImage(systemSymbolName: "paperplane.fill", accessibilityDescription: nil)?.withSymbolConfiguration(cfg) {
        let tinted = NSImage(size: img.size, flipped: false) { r in
            NSColor.white.set()
            img.draw(in: r)
            r.fill(using: .sourceIn)
            return true
        }
        let drawSize = tinted.size
        let dest = NSRect(
            x: (CGFloat(px) - drawSize.width) / 2,
            y: (CGFloat(px) - drawSize.height) / 2,
            width: drawSize.width,
            height: drawSize.height
        )
        tinted.draw(in: dest)
    }

    NSGraphicsContext.restoreGraphicsState()
    let data = rep.representation(using: .png, properties: [:])!
    try data.write(to: URL(fileURLWithPath: "\(outDir)/\(name)"))
}
print("Iconset generated at \(outDir)")
