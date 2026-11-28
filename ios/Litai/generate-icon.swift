import AppKit
let size = NSSize(width: 1024, height: 1024)
let image = NSImage(size: size)
image.lockFocus()
NSColor(calibratedRed: 0.08, green: 0.09, blue: 0.14, alpha: 1).setFill()
NSBezierPath(rect: NSRect(origin: .zero, size: size)).fill()
NSColor(calibratedRed: 0.16, green: 0.15, blue: 0.41, alpha: 1).setFill()
NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 180, yRadius: 180).fill()
let path = NSBezierPath(); path.move(to: NSPoint(x: 267,y: 295)); path.line(to: NSPoint(x: 512,y: 757)); path.line(to: NSPoint(x: 757,y: 295)); path.lineWidth = 45; path.lineJoinStyle = .round
NSColor(calibratedRed: 0.77, green: 0.80, blue: 1, alpha: 1).setStroke(); path.stroke()
let horizon = NSBezierPath(); horizon.move(to:NSPoint(x: 267,y: 230)); horizon.line(to:NSPoint(x: 757,y: 230)); horizon.lineWidth=14; horizon.stroke()
image.unlockFocus()
let bitmap = NSBitmapImageRep(data: image.tiffRepresentation!)!
try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
