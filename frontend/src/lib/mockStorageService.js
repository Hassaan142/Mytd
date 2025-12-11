//@flow
import type { IStorageService } from 'typedefs';

type Value = { [string]: string | number };

class MockStorageService implements IStorageService {
  values: Value = {};
  get = (key: string): string | number | null => {
    return this.values[key] !== undefined ? this.values[key] : null;
  };
  set = (key: string, value: string | number) => {
    this.values[key] = value;
  };
  remove = (key: string) => {
    delete this.values[key];
  };
}

const mockStorageService = new MockStorageService();
export default mockStorageService;
