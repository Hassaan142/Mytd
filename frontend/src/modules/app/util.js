//@flow
import isEmpty from 'lodash/isEmpty';
import isArray from 'lodash/isArray';
import isObject from 'lodash/isObject';
import has from 'lodash/has';
import get from 'lodash/get';
import generator from 'generate-password-browser';
import path from 'path-browserify';

export const isArrayInArray = <T>(arr: Array<*>, item: T) => {
  const itemAsString = JSON.stringify(item);
  return arr.some((ele: T) => {
    return JSON.stringify(ele) === itemAsString;
  });
};

export const padLeft = (data: number, size: number, paddingChar: string = '0') => {
  const strData = String(data);
  return strData.length > size
    ? strData
    : (new Array(size + 1).join(paddingChar) + strData).slice(-size);
};

export const generatePassword = () => {
  return generator.generate({
    length: 10,
    numbers: true,
    excludeSimilarCharacters: true,
  });
};

const getCrudNonFieldErrors = (error: *, codesOrMessages: string = 'messages') => {
  const useCode = codesOrMessages === 'codes';

  if (get(error, 'status') === 500) return ['An error occurred.'];

  if (!error || isEmpty(error)) {
    return [];
  }

  if (isArray(error)) {
    return error.map((err) => (useCode ? err.code : err.message));
  }

  if (isArray(error.nonFieldErrors)) {
    return error.nonFieldErrors.map((err) => (useCode ? err.code : err.message));
  }

  if (isObject(error)) {
    if (has(error, 'message') && has(error, 'code')) {
      return useCode ? [error.code] : [error.message];
    }

    return Object.entries(error)
      .filter(([key]) => !isNaN(key))
      .map(([, err]) => (useCode ? err.code : err.message));
  }

  // unknown error
  return [null];
};

export const getFileFromUrl = async (url, defaultType = 'image/jpeg') => {
  const response = await fetch(url);
  const data = await response.blob();
  return new File([data], path.basename(url.split('?')[0]), {
    type: data.type || getType(url) || defaultType,
  });
};

export const getCrudNonFieldErrorMessages = (error: *) => getCrudNonFieldErrors(error, 'messages');
export const getCrudNonFieldErrorCodes = (error: *) => getCrudNonFieldErrors(error, 'codes');

export const normalizeOverflownIndex = (arrayLength: number, index: number): number => {
  if (index < 0) {
    if (index < arrayLength * -1) {
      index = index % arrayLength;
    }
    index = arrayLength + index;
    return normalizeOverflownIndex(arrayLength, index);
  }
  return index < arrayLength ? index : index % arrayLength;
};
export const getOverflowed = <T>(arr: Array<T>, index: number): T =>
  arr[normalizeOverflownIndex(arr.length, index)];
