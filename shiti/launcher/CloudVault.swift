// One authenticated envelope operation. No Keychain entitlement or session API.
// Input and output are JSON via anonymous pipes; errors carry no sensitive data.
import Foundation
import CryptoKit

private enum VaultError: Error { case invalid }
private struct Request: Decodable {
    let op: String
    let key: Data
    let value: Data
}

private func requirePipe(_ fd: Int32) throws {
    var info = stat()
    guard fstat(fd, &info) == 0, info.st_mode & S_IFMT == S_IFIFO else {
        throw VaultError.invalid
    }
}

private func operate() throws {
    guard CommandLine.arguments.count == 1 else { throw VaultError.invalid }
    try requirePipe(STDIN_FILENO)
    try requirePipe(STDOUT_FILENO)
    let input = FileHandle.standardInput
    var bytes = Data()
    while let chunk = try input.read(upToCount: 8192), !chunk.isEmpty {
        bytes.append(chunk)
        if bytes.count > 8192 { throw VaultError.invalid }
    }
    let request = try JSONDecoder().decode(Request.self, from: bytes)
    guard request.key.count == 32, !request.value.isEmpty else { throw VaultError.invalid }
    let context = Data("local.paper.shiti.repository.v1".utf8)
    let key = SymmetricKey(data: request.key)
    let output: Data
    switch request.op {
    case "seal":
        // CryptoKit generates a fresh random 96-bit nonce for each envelope.
        let box = try AES.GCM.seal(request.value, using: key, authenticating: context)
        guard let combined = box.combined else { throw VaultError.invalid }
        output = combined
    case "open":
        let box = try AES.GCM.SealedBox(combined: request.value)
        output = try AES.GCM.open(box, using: key, authenticating: context)
    default:
        throw VaultError.invalid
    }
    let result = try JSONEncoder().encode(["value": output])
    try FileHandle.standardOutput.write(contentsOf: result)
}

do { try operate() } catch { exit(1) }
