export function testStatus(testName, statusCodeExpected) {
    if (!statusCodeExpected)
        statusCodeExpected = 200;
    client.test(
        testName,
        () => client.assert(response.status === statusCodeExpected, `Response status is not ${statusCodeExpected}`));
}
